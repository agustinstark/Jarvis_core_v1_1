"""
command_router.py — Despacha comandos al módulo correcto.

A diferencia del router original del diseño (substring sin prioridad), este:
  - Evalúa rutas en orden de prioridad (lo específico primero).
  - Soporta match exacto para comandos sensibles (voz on/off, salir).
  - Devuelve (módulo, patrón_matcheado) para que el Core pueda loguearlo.
  - Si nada matchea -> ("core", "") y el Core decide qué hacer (default).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Route:
    module: str
    pattern: str
    exact: bool = False


class CommandRouter:
    """
    Configura rutas como (módulo, [patrones], exact_only).
    El orden importa: la primera ruta que matchea gana.
    """

    def __init__(self) -> None:
        # Lista explícita, de más específica a más genérica.
        self._routes: list[Route] = [
            # --- IA / Claude ---
            Route("ai", "pensar",           exact=False),
            Route("ai", "pregunta",         exact=False),
            Route("ai", "construir",        exact=False),
            Route("ai", "analizar",         exact=False),
            Route("ai", "investigar",       exact=False),
            Route("ai", "mejorar armadura", exact=False),
            Route("ai", "idea ",            exact=False),
            Route("ai", "modo ia",          exact=False),
            Route("ai", "ia on",            exact=False),
            Route("ai", "ia off",           exact=False),
            Route("ai", "activar ia",       exact=False),
            Route("ai", "desactivar ia",    exact=False),
            Route("ai", "ia",               exact=True),
            Route("ai", "inteligencia",     exact=True),

            # --- seguridad (comandos críticos) ---
            Route("security", "lockdown", exact=True),
            Route("security", "desbloquear", exact=False),
            Route("security", "alerta", exact=False),
            Route("security", "seguridad", exact=False),
            Route("security", "zonas", exact=False),
            Route("security", "acceso", exact=False),
            Route("security", "cambiar pin", exact=False),

            # --- vigilancia ---
            Route("surveillance", "cámara", exact=False),
            Route("surveillance", "camara", exact=False),
            Route("surveillance", "vigilancia", exact=False),
            Route("surveillance", "movimiento", exact=False),
            Route("surveillance", "eventos", exact=False),
            Route("surveillance", "simular", exact=False),
            Route("surveillance", "alertas", exact=False),
            Route("surveillance", "cámaras", exact=False),

            # --- drones ---
            Route("drones", "drone", exact=False),
            Route("drones", "dron", exact=False),
            Route("drones", "despegar", exact=False),
            Route("drones", "aterrizar", exact=False),
            Route("drones", "patrulla", exact=False),

            # --- CAD / planos ---
            Route("cad", "plano", exact=False),
            Route("cad", "blueprint", exact=False),
            Route("cad", "diseñar", exact=False),
            Route("cad", "disenar", exact=False),
            Route("cad", "armadura", exact=False),

            # --- proyectos ---
            Route("projects", "proyecto", exact=False),
            Route("projects", "tarea", exact=False),
            Route("projects", "task", exact=False),

            # --- voz (controles, exactos) ---
            Route("voice", "silenciar", exact=True),
            Route("voice", "hablar", exact=True),
            Route("voice", "voz", exact=True),

            # --- sistema (genéricos) ---
            Route("core", "estado", exact=False),
            Route("core", "status", exact=False),
            Route("core", "sistema", exact=False),
            Route("core", "hola", exact=False),
            Route("core", "salir", exact=True),
            Route("core", "apagar", exact=True),
            Route("core", "exit", exact=True),
            Route("core", "quit", exact=True),
        ]

    def route(self, command: str) -> Route:
        """Devuelve la ruta que aplica. Si nada matchea, ruta 'core' vacía."""
        cmd = (command or "").lower().strip()
        if not cmd:
            return Route("core", "")
        for r in self._routes:
            if r.exact:
                if cmd == r.pattern:
                    return r
            else:
                if r.pattern in cmd:
                    return r
        return Route("core", "")

    def add_route(self, module: str, pattern: str, exact: bool = False) -> None:
        """Para que módulos externos se registren dinámicamente."""
        self._routes.insert(0, Route(module, pattern, exact))
