"""
jarvis_core.py — El cerebro. Instancia y coordina todos los módulos.
"""

from __future__ import annotations

import logging
from typing import Optional

from jarvis.core.command_router import CommandRouter
from jarvis.core.event_manager import EventManager
from jarvis.memory.memory_manager import MemoryManager
from jarvis.voice.voice_manager import VoiceManager, hablar, init_voice

# Módulos de dominio
from jarvis.security.security_manager import SecurityManager, AlarmLevel
from jarvis.surveillance.surveillance_manager import SurveillanceManager
from jarvis.projects.project_manager import ProjectManager
from jarvis.drones.drone_manager import DroneManager
from jarvis.cad.cad_manager import CADManager
from jarvis.ai.ai_manager import AIManager

logger = logging.getLogger("jarvis.core")


class JarvisCore:
    """
    Punto único de orquestación. Los módulos no se referencian entre sí;
    solo el Core sabe de todos, y el router decide quién responde a qué.
    """

    def __init__(
        self,
        db_path: str = "jarvis.db",
        con_voz: bool = True,
    ) -> None:
        self.system_status = "INITIALIZING"

        # Capa de persistencia
        self.memory = MemoryManager(db_path=db_path)

        # Capa de eventos (depende de memory)
        self.events = EventManager(self.memory)

        # Capa de voz (independiente; usa su propio backend)
        self.voice: VoiceManager = init_voice(habilitado=con_voz)

        # Router
        self.router = CommandRouter()

        # Managers de dominio
        self.security = SecurityManager(self.memory, self.events)
        self.surveillance = SurveillanceManager(self.memory, self.events)
        self.projects = ProjectManager(self.memory, self.events)
        self.drones = DroneManager(self.memory, self.events)
        self.cad = CADManager(self.memory, self.events)
        self.ai  = AIManager(self.memory, self.events)

        self.system_status = "ONLINE"
        self.events.log("JARVIS Core ONLINE", "INFO", "core")

    # ------------------------------------------------------------------ #
    # Procesamiento de comandos (entry point del loop)
    # ------------------------------------------------------------------ #

    def process_command(self, command: str) -> str:
        """
        Despacha un comando al módulo correcto.
        - Vacío/whitespace -> no hace nada.
        - Comando de salida -> devuelve "__EXIT__" (el main lo interpreta).
        - Cualquier excepción -> se loguea y el bucle sigue vivo.
        """
        if not command or not command.strip():
            return ""

        # Guardar turno del usuario en historial
        self.memory.append_turn("user", command)

        # Salir es match exacto, lo gestionamos aquí para que el bucle pare
        # antes de pasar por el router y los managers.
        cmd_norm = command.lower().strip()
        if cmd_norm in ("salir", "apagar", "exit", "quit"):
            self.events.log("Comando de salida recibido", "INFO", "core")
            self.memory.append_turn("jarvis", "Apagando sistemas. Hasta luego.")
            hablar("Apagando sistemas. Hasta luego.")
            return "__EXIT__"

        # Ruta
        ruta = self.router.route(command)
        self.events.log(
            f"CMD: {command!r} -> {ruta.module} (match={ruta.pattern!r})",
            "INFO",
            "core",
        )

        try:
            respuesta = self._dispatch(ruta.module, command)
        except Exception as e:
            self.events.log(
                f"Error no controlado en módulo '{ruta.module}': {e}",
                "ERROR",
                "core",
            )
            respuesta = f"Error procesando el comando en el módulo {ruta.module}."

        self.memory.append_turn("jarvis", respuesta)
        return respuesta

    def _dispatch(self, module: str, command: str) -> str:
        if module == "security":
            return self.security.handle(command)
        if module == "surveillance":
            return self.surveillance.handle(command)
        if module == "projects":
            return self.projects.handle(command)
        if module == "drones":
            return self.drones.handle(command)
        if module == "cad":
            return self.cad.handle(command)
        if module == "voice":
            return self.voice.handle(command)
        if module == "ai":
            return self.ai.handle(command)
        # core / fallback
        return self._handle_core(command)

    def _handle_core(self, command: str) -> str:
        cmd = command.lower().strip()
        if cmd in ("estado", "status", "sistema"):
            return self.get_status()
        if cmd in ("hola", "hello", "buenos dias", "buenas"):
            return "Hola. JARVIS Core en línea. ¿En qué puedo ayudarte?"
        if cmd in ("ayuda", "help", "?"):
            return self._help()
        # Fallback genérico — primero intentar con IA si modo global activo
        respuesta_ia = self.ai.respuesta_libre(command)
        if respuesta_ia is not None:
            return respuesta_ia
        return (
            "Comando no reconocido. Prueba: 'estado', 'hola', 'ayuda', "
            "'cámaras', 'estado seguridad', 'armaduras', 'drones', "
            "'proyectos', 'voz', 'ia', 'construir <idea>', 'pensar <pregunta>', 'salir'."
        )

    def _help(self) -> str:
        return (
            "Comandos disponibles:\n"
            "  Sistema:    estado, hola, ayuda, salir\n"
            "  Seguridad:  estado seguridad, alerta <nivel>, zonas, "
            "lockdown, desbloquear <PIN>\n"
            "  Vigilancia: cámaras, registrar camara <id> <nombre> <zona>, "
            "eventos, simular, alerta\n"
            "  Proyectos:  proyectos, crear proyecto <nombre>, "
            "agregar tarea <proy> <texto>, tareas <proy>\n"
            "  Drones:     drones, registrar drone <id> <nombre>, "
            "despegar <id>, aterrizar <id>, patrulla <id>\n"
            "  CAD:        armaduras, armadura mark <N>, "
            "diseñar armadura <nombre>, plano <id>, listar planos\n"
            "  Voz:        voz, silenciar, hablar"
        )

    # ------------------------------------------------------------------ #
    # Estado
    # ------------------------------------------------------------------ #

    def get_status(self) -> str:
        lineas = [
            f"=== JARVIS Core :: {self.system_status} ===",
            f"  Seguridad:    {self.security.status()}",
            f"  Vigilancia:   {self.surveillance.status()}",
            f"  Proyectos:    {self.projects.status()}",
            f"  Drones:       {self.drones.status()}",
            f"  CAD:          {self.cad.status()}",
            f"  IA (Claude):  {self.ai.status()}",
            f"  Voz:          {'ON' if self.voice.activo else 'OFF'}",
        ]
        return "\n".join(lineas)

    # ------------------------------------------------------------------ #
    # Shutdown
    # ------------------------------------------------------------------ #

    def shutdown(self) -> None:
        self.events.log("JARVIS Core apagándose", "INFO", "core")
        self.system_status = "OFFLINE"
        try:
            self.voice.shutdown()
        except Exception:
            logger.exception("Error cerrando voice manager")
        # Loguear OFFLINE ANTES de cerrar la BD.
        self.events.log("JARVIS Core OFFLINE", "INFO", "core")
        try:
            self.memory.close()
        except Exception:
            logger.exception("Error cerrando memory manager")
