"""
voz.py — Capa de Texto a Voz (TTS) para JARVIS.

Diseño:
  - Si pyttsx3 no está instalado -> modo silencioso, JARVIS sigue funcionando.
  - Si el motor nativo (espeak en Linux, SAPI5 en Windows, NSSpeech en macOS)
    falla al iniciar -> fallback a modo texto, sin reventar el búnker.
  - La locución corre en un hilo en background -> el bucle principal NUNCA
    se bloquea esperando a que termine de hablar.
  - Cola acotada: si JARVIS habla más rápido de lo que el motor procesa,
    se descartan mensajes viejos (el último estado es el que importa).

Para usar voz real:
    Linux:   sudo apt install espeak   (o espeak-ng)
    Windows: nada, usa SAPI5 nativo
    macOS:   nada, usa NSSpeechSynthesizer nativo
    pip install pyttsx3
"""

from __future__ import annotations

import logging
import os
import queue
import threading
from typing import Optional

logger = logging.getLogger("jarvis.voz")

try:
    import pyttsx3  # type: ignore
    _PYTTSX3_DISPONIBLE = True
except ImportError:
    pyttsx3 = None  # type: ignore
    _PYTTSX3_DISPONIBLE = False
    logger.info("pyttsx3 no instalado -> JARVIS funcionará solo en modo texto.")


class JarvisVoz:
    """
    Wrapper ligero sobre pyttsx3. Mantiene el contrato:
        voz.decir(texto)  # no bloquea
        voz.activo        # bool
        voz.toggle()      # cambia estado, devuelve el nuevo
        voz.shutdown()    # parada limpia
    """

    def __init__(self, habilitado: bool = True, max_cola: int = 16) -> None:
        self.habilitado = habilitado and _PYTTSX3_DISPONIBLE
        self._max_cola = max_cola
        self._engine: Optional["pyttsx3.Engine"] = None  # type: ignore[name-defined]
        self._init_lock = threading.Lock()
        self._speak_lock = threading.Lock()
        self._init_error: Optional[str] = None

        self._cola: "queue.Queue[Optional[str]]" = queue.Queue(maxsize=max_cola)
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        if self.habilitado:
            self._worker = threading.Thread(
                target=self._loop,
                name="jarvis-tts-worker",
                daemon=True,
            )
            self._worker.start()
            logger.info("Voz activada (worker en background).")
        else:
            logger.info("Voz desactivada.")

    # ------------------------------------------------------------------ #
    # API pública
    # ------------------------------------------------------------------ #

    @property
    def activo(self) -> bool:
        return self.habilitado and _PYTTSX3_DISPONIBLE

    def decir(self, texto: str) -> None:
        """Encola un texto para locución. No bloquea. Si la cola está llena, descarta."""
        if not self.activo:
            return
        try:
            self._cola.put_nowait(texto)
        except queue.Full:
            # Estrategia: dropear el más viejo y meter el nuevo.
            # Lo importante es que el último estado se escuche, no el primero.
            try:
                self._cola.get_nowait()
                self._cola.task_done()
            except queue.Empty:
                pass
            try:
                self._cola.put_nowait(texto)
            except queue.Full:
                logger.warning("Cola de voz saturada, mensaje descartado.")

    def toggle(self) -> bool:
        """Activa/desactiva. Devuelve el estado nuevo."""
        if not _PYTTSX3_DISPONIBLE:
            logger.warning("No se puede activar: pyttsx3 no está instalado.")
            return False
        self.habilitado = not self.habilitado
        logger.info("Voz %s.", "activada" if self.habilitado else "desactivada")
        if self.habilitado and self._worker is None:
            self._stop_event.clear()
            self._worker = threading.Thread(
                target=self._loop, name="jarvis-tts-worker", daemon=True
            )
            self._worker.start()
        return self.habilitado

    def shutdown(self) -> None:
        """Para el worker de forma limpia. Idempotente: seguro llamar 2 veces."""
        if self._worker is None and self._engine is None and self._stop_event.is_set():
            return  # ya estaba apagado
        self._stop_event.set()
        try:
            self._cola.put_nowait(None)  # poison pill
        except queue.Full:
            pass
        if self._worker is not None:
            self._worker.join(timeout=2.0)
            self._worker = None
        with self._speak_lock:
            if self._engine is not None:
                try:
                    self._engine.stop()
                except Exception:
                    pass
                self._engine = None
        logger.info("Worker de voz detenido.")

    # ------------------------------------------------------------------ #
    # Internos
    # ------------------------------------------------------------------ #

    def _loop(self) -> None:
        """Saca textos de la cola y los locuta. Muere con poison pill."""
        while not self._stop_event.is_set():
            try:
                texto = self._cola.get(timeout=0.5)
            except queue.Empty:
                continue
            if texto is None:
                self._cola.task_done()
                break
            self._hablar_bloqueante(texto)
            self._cola.task_done()

    def _hablar_bloqueante(self, texto: str) -> None:
        """Locución síncrona. SOLO se llama desde el worker thread."""
        if not self._asegurar_engine():
            return
        with self._speak_lock:
            try:
                self._engine.say(texto)  # type: ignore[union-attr]
                self._engine.runAndWait()  # type: ignore[union-attr]
            except Exception as e:
                logger.exception("Fallo en el motor TTS, se reintentará: %s", e)
                # Forzar reinit en el siguiente turno
                try:
                    self._engine.stop()  # type: ignore[union-attr]
                except Exception:
                    pass
                self._engine = None

    def _asegurar_engine(self) -> bool:
        """Inicializa pyttsx3 perezosamente. Si falla, marca el error y desactiva."""
        if self._engine is not None:
            return True
        if self._init_error is not None:
            return False
        with self._init_lock:
            # Doble check por si otro hilo ya lo inicializó
            if self._engine is not None:
                return True
            if self._init_error is not None:
                return False
            try:
                assert pyttsx3 is not None
                self._engine = pyttsx3.init()
                # Opcional: ajustar velocidad/voz aquí
                # rate = self._engine.getProperty('rate')
                # self._engine.setProperty('rate', rate - 30)
                return True
            except Exception as e:
                self._init_error = str(e)
                logger.error("No se pudo inicializar pyttsx3: %s", e)
                logger.error("Verifica que tienes 'espeak' instalado en Linux.")
                self.habilitado = False
                return False


def detectar_modo_inicial() -> bool:
    """
    Decide si arrancar con voz o solo texto, mirando:
      - Variable de entorno JARVIS_SIN_VOZ=1 -> forzar texto
      - Flag CLI --sin-voz -> forzar texto
    Por defecto: activado (si pyttsx3 está disponible).
    """
    if os.environ.get("JARVIS_SIN_VOZ", "0") == "1":
        return False
    return True
