"""
surveillance_manager.py — Módulo de vigilancia del búnker.

Responsabilidades:
  - Registro de cámaras y sensores (id, nombre, zona, tipo de fuente).
  - Generación de eventos (mock o real; hoy mock, mañana RTSP/USB).
  - Log de eventos con severidad.
  - Comandos: camaras, registrar camara, eventos, simular, alerta.
"""

from __future__ import annotations

import logging
import random
import uuid
from datetime import datetime
from enum import IntEnum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from jarvis.core.event_manager import EventManager
    from jarvis.memory.memory_manager import MemoryManager

from jarvis.voice.voice_manager import hablar

logger = logging.getLogger("jarvis.surveillance")


class Severity(IntEnum):
    INFO = 1
    WARNING = 2
    CRITICAL = 3


SEVERITY_NAMES = {
    Severity.INFO: "INFO",
    Severity.WARNING: "ALERTA",
    Severity.CRITICAL: "CRÍTICO",
}

# Tipos de fuente soportados (mock ahora; real cuando haya hardware)
FUENTES_VALIDAS = ("mock", "rtsp", "usb", "onvif")

# Plantillas de eventos mock (suficientes para demos y tests)
MOCK_TEMPLATES = [
    (Severity.INFO,     "Movimiento leve detectado en {zona}"),
    (Severity.INFO,     "Rutina de vigilancia completada en {zona}"),
    (Severity.WARNING,  "Movimiento sostenido en {zona}. Verificando."),
    (Severity.WARNING,  "Objeto no identificado en {zona}"),
    (Severity.CRITICAL, "Intruso detectado en {zona}. Activando protocolo."),
    (Severity.CRITICAL, "Pérdida de señal con cámara {camara_id} en {zona}"),
]

NS = "surveillance"


class SurveillanceManager:
    def __init__(
        self,
        memory: "MemoryManager",
        events: "EventManager",
    ) -> None:
        self._memory = memory
        self._events = events
        self._init_cameras_default()
        self._events.log(
            f"SurveillanceManager listo. Cámaras: "
            f"{len(self._memory.list_keys(NS, 'cam.'))}",
            "INFO",
            "surveillance",
        )

    # ------------------------------------------------------------------ #
    # Init
    # ------------------------------------------------------------------ #

    def _init_cameras_default(self) -> None:
        if self._memory.list_keys(NS, "cam."):
            return
        cams_default = [
            ("CAM-01", "Perímetro norte",   "perimetro",  "mock"),
            ("CAM-02", "Hangar principal",  "hangar",     "mock"),
            ("CAM-03", "Laboratorio",       "laboratorio", "mock"),
            ("CAM-04", "Armería",           "armenia",     "mock"),
            ("CAM-05", "Sala de servidores", "sala de servidores", "mock"),
        ]
        for cam_id, nombre, zona, fuente in cams_default:
            self._memory.store(NS, f"cam.{cam_id}", {
                "nombre": nombre,
                "zona": zona,
                "fuente": fuente,
                "url": None,
                "status": "online",
            })
        self._events.log(
            f"Cámaras por defecto creadas: {len(cams_default)}", "INFO", "surveillance"
        )

    # ------------------------------------------------------------------ #
    # Status
    # ------------------------------------------------------------------ #

    def status(self) -> str:
        cams = self._memory.list_keys(NS, "cam.")
        return f"cámaras={len(cams)} | eventos_recientes={len(self._events.query(source='surveillance', limit=100))}"

    # ------------------------------------------------------------------ #
    # Dispatch
    # ------------------------------------------------------------------ #

    def handle(self, command: str) -> str:
        cmd = command.lower().strip()
        try:
            if "cámaras" in cmd or "camaras" in cmd:
                return self._cmd_listar_camaras()
            if cmd.startswith("registrar camara") or cmd.startswith("registrar cámara"):
                return self._cmd_registrar_camara(cmd)
            if "eventos" in cmd:
                n = 10
                partes = cmd.split()
                if len(partes) >= 2 and partes[-1].isdigit():
                    n = min(int(partes[-1]), 50)
                return self._cmd_listar_eventos(n)
            if "simular" in cmd or "mock" in cmd:
                return self._cmd_simular_evento()
            if "alerta" in cmd or "vigilancia" in cmd:
                return self._cmd_alerta_vigilancia()
            return "Comando de vigilancia no reconocido. Prueba: cámaras, registrar camara, eventos, simular, alerta."
        except Exception as e:
            self._events.log(f"Error en surveillance.handle: {e}", "ERROR", "surveillance")
            return f"Error en módulo de vigilancia: {e}"

    # ------------------------------------------------------------------ #
    # Comandos
    # ------------------------------------------------------------------ #

    def _cmd_listar_camaras(self) -> str:
        cams = self._memory.list_keys(NS, "cam.")
        if not cams:
            return "No hay cámaras registradas."
        lineas = [f"Cámaras registradas ({len(cams)}):"]
        for k in cams:
            data = self._memory.get(NS, k, {})
            cam_id = k.replace("cam.", "")
            lineas.append(
                f"  - {cam_id} | {data.get('nombre', '?')} | "
                f"zona: {data.get('zona', '?')} | "
                f"fuente: {data.get('fuente', '?')} | "
                f"estado: {data.get('status', '?')}"
            )
        return "\n".join(lineas)

    def _cmd_registrar_camara(self, cmd: str) -> str:
        # Sintaxis: registrar camara <id> <nombre> <zona> [fuente] [url]
        partes = cmd.split()
        if len(partes) < 4:
            return "Uso: registrar camara <id> <nombre> <zona> [fuente] [url]"
        cam_id = partes[2].upper()
        zona = partes[-2] if len(partes) >= 5 else "perimetro"
        fuente = partes[-1] if len(partes) >= 5 and partes[-1] in FUENTES_VALIDAS else "mock"
        url = partes[-1] if fuente != "mock" and len(partes) >= 6 else None
        nombre = " ".join(partes[3:-2]) if len(partes) >= 6 else partes[3]
        self._memory.store(NS, f"cam.{cam_id}", {
            "nombre": nombre,
            "zona": zona,
            "fuente": fuente,
            "url": url,
            "status": "online",
        })
        self._events.log(
            f"Cámara registrada: {cam_id} ({nombre}) en {zona}", "INFO", "surveillance"
        )
        hablar(f"Cámara {cam_id} registrada en {zona}.")
        return f"✅ Cámara {cam_id} registrada. Fuente: {fuente}."

    def _cmd_listar_eventos(self, n: int = 10) -> str:
        eventos = self._events.query(source="surveillance", limit=n)
        if not eventos:
            return "No hay eventos registrados."
        lineas = [f"Últimos {len(eventos)} eventos de vigilancia:"]
        for e in reversed(eventos):  # cronológico
            lineas.append(
                f"  [{e['ts']}] [{e['level']}] {e['text']}"
            )
        return "\n".join(lineas)

    def _cmd_simular_evento(self) -> str:
        cams = self._memory.list_keys(NS, "cam.")
        if not cams:
            return "No hay cámaras para generar eventos."
        cam_key = random.choice(cams)
        cam_data = self._memory.get(NS, cam_key, {})
        cam_id = cam_key.replace("cam.", "")
        zona = cam_data.get("zona", "?")
        severity, template = random.choice(MOCK_TEMPLATES)
        text = template.format(zona=zona, camara_id=cam_id)
        self._emitir_evento(severity, text)
        if severity == Severity.CRITICAL:
            hablar(f"ALERTA CRÍTICA. {text}")
        elif severity == Severity.WARNING:
            hablar(f"Aviso de vigilancia. {text}")
        return f"[SIMULADO] [{SEVERITY_NAMES[severity]}] {text}"

    def _cmd_alerta_vigilancia(self) -> str:
        criticos = self._events.query(level="CRITICAL", source="surveillance", limit=5)
        if not criticos:
            return "No hay alertas críticas recientes."
        lineas = ["⚠️  Alertas críticas activas:"]
        for e in reversed(criticos):
            lineas.append(f"  - {e['ts']}: {e['text']}")
        return "\n".join(lineas)

    # ------------------------------------------------------------------ #
    # API para que otros módulos emitan eventos (p.ej. un sensor real)
    # ------------------------------------------------------------------ #

    def emitir_evento(self, severity: Severity, texto: str, cam_id: Optional[str] = None) -> str:
        """Emite un evento desde código (no desde CLI)."""
        return self._emitir_evento(severity, texto, cam_id)

    def _emitir_evento(
        self,
        severity: Severity,
        texto: str,
        cam_id: Optional[str] = None,
    ) -> str:
        ts = datetime.utcnow().isoformat()
        event_id = uuid.uuid4().hex[:8]
        level_name = {Severity.INFO: "INFO", Severity.WARNING: "WARNING", Severity.CRITICAL: "CRITICAL"}[severity]
        self._events.log(
            f"[{event_id}] cam={cam_id or '-'} | {texto}",
            level_name,
            "surveillance",
        )
        return event_id
