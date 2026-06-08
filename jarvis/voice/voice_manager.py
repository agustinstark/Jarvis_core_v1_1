"""
voice_manager.py — Capa de voz de alto nivel.

Responsabilidad:
  - Inicializar / apagar el backend (voz_backend.JarvisVoz).
  - Exponer la función hablar() global para que cualquier módulo hable
    sin acoplarse al backend.
  - Manejar comandos de voz (silenciar / hablar / voz).
"""

from __future__ import annotations

import logging
import threading
from typing import Optional

from .voz_backend import JarvisVoz, detectar_modo_inicial

logger = logging.getLogger("jarvis.voice")

# Instancia global del manager, inicializada por el Core.
_voice: Optional["VoiceManager"] = None
_init_lock = threading.Lock()


class VoiceManager:
    def __init__(self, habilitado: bool = True) -> None:
        self._backend = JarvisVoz(habilitado=habilitado)
        logger.info(
            "VoiceManager inicializado. TTS activo=%s", self._backend.activo
        )

    @property
    def activo(self) -> bool:
        return self._backend.activo

    def decir(self, texto: str) -> None:
        self._backend.decir(texto)

    def toggle(self) -> bool:
        return self._backend.toggle()

    def shutdown(self) -> None:
        self._backend.shutdown()

    # ------------------------------------------------------------------ #
    # Despacho de comandos propios (voz on/off, silenciar, hablar)
    # ------------------------------------------------------------------ #
    def handle(self, command: str) -> str:
        cmd = command.lower().strip()
        if cmd == "voz":
            estado = "activada" if self.activo else "desactivada"
            return f"La voz está {estado}."
        if cmd == "silenciar":
            if not self.activo:
                return "La voz ya estaba desactivada."
            self._backend.habilitado = False
            return "Voz desactivada. Silencio en cabina."
        if cmd == "hablar":
            if self.activo:
                return "La voz ya estaba activada."
            ok = self._backend.toggle()
            if not ok:
                return "No se pudo activar la voz: motor TTS no disponible."
            return "Voz activada. ¿En qué puedo ayudarte?"
        return "Comando de voz no reconocido."


# ---------------------------------------------------------------------------
# API global: hablar() y bootstrap
# ---------------------------------------------------------------------------

def init_voice(habilitado: Optional[bool] = None) -> VoiceManager:
    """Inicializa la voz global. Llamar UNA vez desde main()."""
    global _voice
    with _init_lock:
        if _voice is None:
            if habilitado is None:
                habilitado = detectar_modo_inicial()
            _voice = VoiceManager(habilitado=habilitado)
        return _voice


def hablar(texto: str) -> None:
    """
    Único punto de salida. Imprime por consola y, si la voz está activa,
    encola el texto para locución en background.
    Cualquier módulo puede hacer: from voice.voice_manager import hablar
    """
    print(f"JARVIS: {texto}")
    if _voice is not None:
        _voice.decir(texto)


def get_voice() -> Optional[VoiceManager]:
    return _voice
