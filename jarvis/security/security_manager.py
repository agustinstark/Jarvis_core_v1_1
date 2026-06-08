"""
security_manager.py — Módulo de seguridad del búnker.

Responsabilidades:
  - Mantener el estado de alarma (verde → amarillo → naranja → rojo → lockdown).
  - Controlar acceso por zona con niveles de clearance (1-5).
  - Registrar todos los intentos de acceso.
  - Validar PINs para acciones críticas.
  - Comandos: estado, alerta <nivel>, lockdown, desbloquear, acceso <zona>
"""

from __future__ import annotations

import hashlib
import logging
import os
import secrets
from datetime import datetime
from enum import IntEnum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from jarvis.core.event_manager import EventManager
    from jarvis.memory.memory_manager import MemoryManager

from jarvis.voice.voice_manager import hablar

logger = logging.getLogger("jarvis.security")


class AlarmLevel(IntEnum):
    GREEN = 1
    YELLOW = 2
    ORANGE = 3
    RED = 4
    LOCKDOWN = 5


LEVEL_NAMES = {
    AlarmLevel.GREEN: "verde",
    AlarmLevel.YELLOW: "amarillo",
    AlarmLevel.ORANGE: "naranja",
    AlarmLevel.RED: "rojo",
    AlarmLevel.LOCKDOWN: "LOCKDOWN",
}


# Zonas preconfiguradas del búnker (clearance mínimo requerido)
ZONAS_DEFAULT: dict[str, int] = {
    "perimetro": 1,
    "residencia": 1,
    "hangar": 2,
    "laboratorio": 3,
    "sala de servidores": 3,
    "armenia": 4,  # por si te sientes Tony Stark
    "nucleo": 5,
}

NS = "security"


class SecurityManager:
    def __init__(
        self,
        memory: "MemoryManager",
        events: "EventManager",
    ) -> None:
        self._memory = memory
        self._events = events
        self._init_zones()
        self._init_pins()
        self._alarm = AlarmLevel(
            self._memory.get(NS, "alarm_level", int(AlarmLevel.GREEN))
        )
        self._events.log(
            f"SecurityManager listo. Alarma: {LEVEL_NAMES[self._alarm]}", "INFO", "security"
        )

    # ------------------------------------------------------------------ #
    # Inicialización
    # ------------------------------------------------------------------ #

    def _init_zones(self) -> None:
        if not self._memory.list_keys(NS, "zone."):
            for nombre, clearance in ZONAS_DEFAULT.items():
                self._memory.store(NS, f"zone.{nombre}", {"clearance": clearance})
            self._events.log(
                f"Zonas inicializadas: {len(ZONAS_DEFAULT)}", "INFO", "security"
            )

    def _init_pins(self) -> None:
        if not self._memory.get(NS, "pins"):
            # PIN maestro por defecto. En producción esto debería forzar
            # cambio en el primer arranque.
            default_pin = os.environ.get("JARVIS_PIN_MASTER", "0000")
            self._set_pin("master", default_pin)
            self._events.log(
                "PIN maestro inicializado (cámbialo con: 'cambiar pin <nuevo>')",
                "WARNING",
                "security",
            )

    def _hash_pin(self, pin: str, salt: Optional[str] = None) -> str:
        s = salt or secrets.token_hex(8)
        h = hashlib.sha256((s + pin).encode()).hexdigest()
        return f"{s}${h}"

    def _set_pin(self, user: str, pin: str) -> None:
        self._memory.store(NS, f"pin.{user}", self._hash_pin(pin))

    def _check_pin(self, user: str, pin: str) -> bool:
        stored = self._memory.get(NS, f"pin.{user}")
        if not stored:
            return False
        try:
            salt, _ = stored.split("$", 1)
            return self._hash_pin(pin, salt) == stored
        except (ValueError, AttributeError):
            return False

    # ------------------------------------------------------------------ #
    # Estado / status
    # ------------------------------------------------------------------ #

    def status(self) -> str:
        zonas = len(self._memory.list_keys(NS, "zone."))
        return (
            f"alarma={LEVEL_NAMES[self._alarm]} | "
            f"zonas={zonas} | "
            f"eventos={len(self._events.query(source='security', limit=1000))}"
        )

    def alarm_level(self) -> AlarmLevel:
        return self._alarm

    # ------------------------------------------------------------------ #
    # Dispatch de comandos
    # ------------------------------------------------------------------ #

    def handle(self, command: str) -> str:
        cmd = command.lower().strip()
        try:
            if "estado" in cmd and "seguridad" in cmd:
                return self._cmd_estado()
            if "alerta" in cmd:
                return self._cmd_alerta(cmd)
            if "lockdown" in cmd or "bloqueo total" in cmd:
                return self._cmd_lockdown()
            if "desbloquear" in cmd or "desbloqueo" in cmd:
                return self._cmd_desbloquear(cmd)
            if cmd.startswith("acceso"):
                return self._cmd_acceso(cmd)
            if cmd.startswith("zonas"):
                return self._cmd_listar_zonas()
            if cmd.startswith("cambiar pin"):
                return self._cmd_cambiar_pin(cmd)
            return "Comando de seguridad no reconocido. Prueba: estado seguridad, alerta <nivel>, zonas, acceso <zona>."
        except Exception as e:
            self._events.log(f"Error en security.handle: {e}", "ERROR", "security")
            return f"Error en módulo de seguridad: {e}"

    # ------------------------------------------------------------------ #
    # Comandos individuales
    # ------------------------------------------------------------------ #

    def _cmd_estado(self) -> str:
        zonas = self._memory.list_keys(NS, "zone.")
        lineas = [
            f"Estado de seguridad:",
            f"  Alarma actual: {LEVEL_NAMES[self._alarm].upper()}",
            f"  Zonas configuradas ({len(zonas)}):",
        ]
        for z in zonas:
            data = self._memory.get(NS, z, {})
            lineas.append(
                f"    - {z.replace('zone.', '')}: clearance {data.get('clearance', '?')}"
            )
        return "\n".join(lineas)

    def _cmd_alerta(self, cmd: str) -> str:
        # Parseo robusto: "alerta rojo", "alerta nivel naranja", etc.
        for level, name in LEVEL_NAMES.items():
            if name in cmd or (
                level == AlarmLevel.LOCKDOWN and "lockdown" in cmd
            ):
                self._alarm = level
                self._memory.store(NS, "alarm_level", int(level))
                self._events.log(
                    f"Nivel de alarma cambiado a {name.upper()}", "WARNING", "security"
                )
                hablar(f"Alerta {name}. Cambiando nivel de seguridad.")
                if level == AlarmLevel.LOCKDOWN:
                    hablar("Protocolo de bloqueo total activado. Nadie entra ni sale.")
                return f"Alarma establecida en {name.upper()}."
        return "Nivel de alerta no reconocido. Opciones: verde, amarillo, naranja, rojo, lockdown."

    def _cmd_lockdown(self) -> str:
        self._alarm = AlarmLevel.LOCKDOWN
        self._memory.store(NS, "alarm_level", int(AlarmLevel.LOCKDOWN))
        self._events.log("LOCKDOWN activado manualmente", "CRITICAL", "security")
        hablar("Lockdown activado. Todas las zonas quedan selladas.")
        return "🔒 LOCKDOWN activado. Para salir, usa 'desbloquear <PIN>'."

    def _cmd_desbloquear(self, cmd: str) -> str:
        partes = cmd.split()
        if len(partes) < 2:
            return "Uso: desbloquear <PIN>"
        pin = partes[-1]
        if self._check_pin("master", pin):
            self._alarm = AlarmLevel.GREEN
            self._memory.store(NS, "alarm_level", int(AlarmLevel.GREEN))
            self._events.log("LOCKDOWN desactivado con PIN válido", "INFO", "security")
            hablar("Lockdown desactivado. Sistemas en verde.")
            return "✅ LOCKDOWN desactivado. Alarma en VERDE."
        self._events.log("Intento de desbloqueo con PIN inválido", "ERROR", "security")
        hablar("PIN incorrecto. Alerta registrada.")
        return "❌ PIN incorrecto. El intento ha sido registrado."

    def _cmd_acceso(self, cmd: str) -> str:
        # Sintaxis: "acceso <usuario> <zona> [clearance]"
        partes = cmd.split()
        if len(partes) < 3:
            return "Uso: acceso <usuario> <zona>"
        usuario = partes[1]
        zona = " ".join(partes[2:])
        zona_key = f"zone.{zona}"
        zone_data = self._memory.get(NS, zona_key)
        if not zone_data:
            self._events.log(
                f"Acceso DENEGADO a zona inexistente '{zona}'", "WARNING", "security"
            )
            hablar(f"Acceso denegado. La zona {zona} no existe.")
            return f"❌ Zona '{zona}' no existe en el sistema."
        # Por simplicidad: clearance del usuario = nivel de alarma
        # (en producción esto vendría de un sistema de identidades real)
        user_clearance = int(self._alarm)
        required = zone_data.get("clearance", 5)
        granted = user_clearance >= required
        self._events.log(
            f"Acceso {zona}: usuario={usuario} granted={granted} "
            f"(user_L={user_clearance}, req_L={required})",
            "INFO" if granted else "WARNING",
            "security",
        )
        if granted:
            hablar(f"Acceso concedido a {zona}.")
            return f"✅ Acceso CONCEDIDO a '{zona}' para {usuario}."
        hablar(f"Acceso denegado a {zona}.")
        return f"❌ Acceso DENEGADO a '{zona}'. Clearance insuficiente."

    def _cmd_listar_zonas(self) -> str:
        keys = self._memory.list_keys(NS, "zone.")
        if not keys:
            return "No hay zonas configuradas."
        lineas = ["Zonas del búnker:"]
        for k in keys:
            data = self._memory.get(NS, k, {})
            lineas.append(f"  - {k.replace('zone.', '')} (L{data.get('clearance', '?')})")
        return "\n".join(lineas)

    def _cmd_cambiar_pin(self, cmd: str) -> str:
        partes = cmd.split()
        if len(partes) < 3:
            return "Uso: cambiar pin <nuevo>"
        nuevo = partes[-1]
        if not nuevo.isdigit() or not 4 <= len(nuevo) <= 12:
            return "PIN inválido. Debe ser numérico, 4-12 dígitos."
        self._set_pin("master", nuevo)
        self._events.log("PIN maestro cambiado", "WARNING", "security")
        hablar("PIN maestro actualizado.")
        return "✅ PIN maestro actualizado."

    # ------------------------------------------------------------------ #
    # Hook para que otros módulos disparen alertas
    # ------------------------------------------------------------------ #

    def trigger_alarm(self, level: AlarmLevel, motivo: str) -> None:
        self._alarm = level
        self._memory.store(NS, "alarm_level", int(level))
        self._events.log(
            f"Alarma disparada externamente a {LEVEL_NAMES[level].upper()}: {motivo}",
            "CRITICAL",
            "security",
        )
        hablar(f"ALERTA. {motivo}. Nivel de seguridad {LEVEL_NAMES[level]}.")
