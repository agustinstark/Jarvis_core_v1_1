"""
drone_manager.py — Gestión de drones del búnker.

Estado por dron: docked | patrol | flying | alert | offline
Telemetría mock: batería, altitud, posición, señal.
Comandos: drones, registrar drone, despegar, aterrizar, patrulla, estado drone.
"""

from __future__ import annotations

import logging
import random
import uuid
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jarvis.core.event_manager import EventManager
    from jarvis.memory.memory_manager import MemoryManager

from jarvis.voice.voice_manager import hablar

logger = logging.getLogger("jarvis.drones")

NS = "drones"


class DroneState(str, Enum):
    DOCKED = "docked"
    PATROL = "patrol"
    FLYING = "flying"
    ALERT = "alert"
    OFFLINE = "offline"


class DroneManager:
    def __init__(self, memory: "MemoryManager", events: "EventManager") -> None:
        self._memory = memory
        self._events = events
        self._init_default()
        self._events.log("DroneManager listo", "INFO", "drones")

    def _init_default(self) -> None:
        if self._memory.list_keys(NS, "drone."):
            return
        defaults = [
            ("DRONE-01", "Centinela Norte", "perimetro"),
            ("DRONE-02", "Ojo de Halcón",  "hangar"),
        ]
        for did, nombre, zona in defaults:
            self._memory.store(NS, f"drone.{did}", {
                "nombre": nombre,
                "zona": zona,
                "estado": DroneState.DOCKED.value,
                "bateria": 100,
                "altitud": 0,
                "signal": 98,
            })

    def status(self) -> str:
        n = len(self._memory.list_keys(NS, "drone."))
        activos = sum(
            1 for k in self._memory.list_keys(NS, "drone.")
            if self._memory.get(NS, k, {}).get("estado") != DroneState.DOCKED.value
        )
        return f"drones={n} | activos={activos}"

    def handle(self, command: str) -> str:
        cmd = command.lower().strip()
        try:
            if cmd == "drones" or "listar drones" in cmd:
                return self._listar()
            if cmd.startswith("registrar drone"):
                return self._registrar(cmd)
            if cmd.startswith("despegar"):
                return self._cambiar_estado(cmd, DroneState.FLYING, "Despegando")
            if cmd.startswith("aterrizar"):
                return self._cambiar_estado(cmd, DroneState.DOCKED, "Aterrizando")
            if cmd.startswith("patrulla") or cmd.startswith("patrol"):
                return self._cambiar_estado(cmd, DroneState.PATROL, "Iniciando patrulla")
            if cmd.startswith("estado drone") or cmd.startswith("drone"):
                return self._detalle(cmd)
            return "Comando de drones no reconocido. Prueba: drones, despegar <id>, aterrizar <id>, patrulla <id>."
        except Exception as e:
            self._events.log(f"Error en drones.handle: {e}", "ERROR", "drones")
            return f"Error en drones: {e}"

    def _listar(self) -> str:
        keys = self._memory.list_keys(NS, "drone.")
        if not keys:
            return "No hay drones registrados."
        lineas = [f"Drones ({len(keys)}):"]
        for k in keys:
            data = self._memory.get(NS, k, {})
            did = k.replace("drone.", "")
            lineas.append(
                f"  - {did} | {data.get('nombre', '?')} | "
                f"estado={data.get('estado', '?')} | "
                f"bat={data.get('bateria', '?')}%"
            )
        return "\n".join(lineas)

    def _detalle(self, cmd: str) -> str:
        partes = cmd.split()
        did = partes[-1].upper()
        data = self._memory.get(NS, f"drone.{did}")
        if not data:
            return f"Drone '{did}' no existe."
        return (
            f"Drone {did} ({data.get('nombre')}):\n"
            f"  Estado: {data.get('estado')}\n"
            f"  Zona:   {data.get('zona')}\n"
            f"  Batería: {data.get('bateria')}%\n"
            f"  Altitud: {data.get('altitud')}m\n"
            f"  Señal:   {data.get('signal')}%"
        )

    def _registrar(self, cmd: str) -> str:
        partes = cmd.split()
        if len(partes) < 3:
            return "Uso: registrar drone <id> <nombre> [zona]"
        did = partes[2].upper()
        zona = partes[-1] if len(partes) >= 4 else "perimetro"
        nombre = " ".join(partes[3:-1]) if len(partes) >= 5 else (partes[3] if len(partes) >= 4 else did)
        self._memory.store(NS, f"drone.{did}", {
            "nombre": nombre,
            "zona": zona,
            "estado": DroneState.DOCKED.value,
            "bateria": 100,
            "altitud": 0,
            "signal": 95,
        })
        self._events.log(f"Drone registrado: {did}", "INFO", "drones")
        return f"✅ Drone {did} registrado en {zona}."

    def _cambiar_estado(self, cmd: str, nuevo: DroneState, verbo: str) -> str:
        partes = cmd.split()
        if len(partes) < 2:
            return f"Uso: {partes[0]} <drone_id>"
        did = partes[1].upper()
        data = self._memory.get(NS, f"drone.{did}")
        if not data:
            return f"Drone '{did}' no existe."
        anterior = data.get("estado")
        data["estado"] = nuevo.value
        # Telemetría mock
        if nuevo == DroneState.FLYING:
            data["altitud"] = random.randint(20, 80)
            data["bateria"] = max(40, data.get("bateria", 100) - 5)
        elif nuevo == DroneState.DOCKED:
            data["altitud"] = 0
            data["bateria"] = min(100, data.get("bateria", 50) + 30)
        self._memory.store(NS, f"drone.{did}", data)
        self._events.log(
            f"Drone {did}: {anterior} -> {nuevo.value}", "INFO", "drones"
        )
        hablar(f"{verbo} drone {did}.")
        return f"✅ Drone {did}: {anterior} → {nuevo.value}."
