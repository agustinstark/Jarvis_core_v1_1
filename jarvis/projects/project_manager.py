"""
project_manager.py — Gestión de proyectos del búnker.

Cada proyecto: nombre, descripción, estado, tareas.
Persistencia en SQLite (namespace 'projects').
Comandos: proyectos, crear proyecto, tareas, agregar tarea, completar.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jarvis.core.event_manager import EventManager
    from jarvis.memory.memory_manager import MemoryManager

from jarvis.voice.voice_manager import hablar

logger = logging.getLogger("jarvis.projects")

NS = "projects"

ESTADOS = ("planificacion", "activo", "pausado", "completado", "cancelado")


class ProjectManager:
    def __init__(self, memory: "MemoryManager", events: "EventManager") -> None:
        self._memory = memory
        self._events = events
        self._events.log("ProjectManager listo", "INFO", "projects")

    def status(self) -> str:
        n = len(self._memory.list_keys(NS, "proj."))
        return f"proyectos={n}"

    def handle(self, command: str) -> str:
        cmd = command.lower().strip()
        try:
            if cmd == "proyectos" or "listar proyectos" in cmd:
                return self._listar()
            if cmd.startswith("crear proyecto"):
                return self._crear(cmd)
            if cmd.startswith("estado proyecto"):
                return self._detalle(cmd)
            if cmd.startswith("agregar tarea") or cmd.startswith("añadir tarea"):
                return self._agregar_tarea(cmd)
            if cmd.startswith("completar tarea"):
                return self._completar_tarea(cmd)
            if cmd.startswith("tareas"):
                return self._listar_tareas(cmd)
            return "Comando de proyectos no reconocido. Prueba: proyectos, crear proyecto <nombre>, tareas <proyecto>."
        except Exception as e:
            self._events.log(f"Error en projects.handle: {e}", "ERROR", "projects")
            return f"Error en proyectos: {e}"

    # ------------------------------------------------------------------ #

    def _listar(self) -> str:
        keys = self._memory.list_keys(NS, "proj.")
        if not keys:
            return "No hay proyectos. Crea uno con: 'crear proyecto <nombre>'."
        lineas = [f"Proyectos ({len(keys)}):"]
        for k in keys:
            data = self._memory.get(NS, k, {})
            nombre = k.replace("proj.", "")
            lineas.append(
                f"  - [{data.get('estado', '?')}] {nombre}: "
                f"{data.get('descripcion', '')[:50]}"
            )
        return "\n".join(lineas)

    def _crear(self, cmd: str) -> str:
        partes = cmd.split(maxsplit=2)
        if len(partes) < 3:
            return "Uso: crear proyecto <nombre> [descripción]"
        nombre = partes[2].split()[0]
        descripcion = " ".join(partes[2].split()[1:]) or "Sin descripción"
        pid = uuid.uuid4().hex[:8]
        self._memory.store(NS, f"proj.{nombre}", {
            "id": pid,
            "descripcion": descripcion,
            "estado": "planificacion",
            "creado": datetime.utcnow().isoformat(),
            "tareas": [],
        })
        self._events.log(f"Proyecto creado: {nombre}", "INFO", "projects")
        hablar(f"Proyecto {nombre} creado. Listo para empezar.")
        return f"✅ Proyecto '{nombre}' creado (id={pid})."

    def _detalle(self, cmd: str) -> str:
        partes = cmd.split(maxsplit=2)
        if len(partes) < 3:
            return "Uso: estado proyecto <nombre>"
        nombre = partes[2]
        data = self._memory.get(NS, f"proj.{nombre}")
        if not data:
            return f"Proyecto '{nombre}' no existe."
        tareas = data.get("tareas", [])
        lineas = [
            f"Proyecto: {nombre}",
            f"  Estado: {data.get('estado')}",
            f"  Descripción: {data.get('descripcion')}",
            f"  Creado: {data.get('creado')}",
            f"  Tareas ({len(tareas)}):",
        ]
        for t in tareas:
            marca = "✓" if t.get("done") else "○"
            lineas.append(f"    {marca} {t.get('text')}")
        return "\n".join(lineas)

    def _agregar_tarea(self, cmd: str) -> str:
        # agregar tarea <proyecto> <texto...>
        partes = cmd.split(maxsplit=2)
        if len(partes) < 3:
            return "Uso: agregar tarea <proyecto> <texto>"
        nombre = partes[2].split()[0]
        texto = " ".join(partes[2].split()[1:])
        data = self._memory.get(NS, f"proj.{nombre}")
        if not data:
            return f"Proyecto '{nombre}' no existe."
        data.setdefault("tareas", []).append({
            "id": uuid.uuid4().hex[:6],
            "text": texto,
            "done": False,
            "created": datetime.utcnow().isoformat(),
        })
        self._memory.store(NS, f"proj.{nombre}", data)
        self._events.log(f"Tarea agregada a {nombre}: {texto}", "INFO", "projects")
        return f"✅ Tarea agregada a '{nombre}'."

    def _completar_tarea(self, cmd: str) -> str:
        # completar tarea <proyecto> <id|todo>
        partes = cmd.split(maxsplit=2)
        if len(partes) < 3:
            return "Uso: completar tarea <proyecto> <id|texto>"
        nombre = partes[2].split()[0]
        target = " ".join(partes[2].split()[1:])
        data = self._memory.get(NS, f"proj.{nombre}")
        if not data:
            return f"Proyecto '{nombre}' no existe."
        for t in data.get("tareas", []):
            if t.get("id") == target or target in t.get("text", ""):
                t["done"] = True
                t["done_at"] = datetime.utcnow().isoformat()
                self._memory.store(NS, f"proj.{nombre}", data)
                self._events.log(
                    f"Tarea completada en {nombre}: {t['text']}", "INFO", "projects"
                )
                return f"✅ Tarea completada: {t['text']}"
        return f"No se encontró la tarea '{target}' en {nombre}."

    def _listar_tareas(self, cmd: str) -> str:
        partes = cmd.split(maxsplit=1)
        if len(partes) < 2:
            return "Uso: tareas <proyecto>"
        nombre = partes[1]
        return self._detalle(f"estado proyecto {nombre}")
