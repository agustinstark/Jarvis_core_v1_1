"""
ai_manager.py — Módulo de Inteligencia Real de JARVIS.

Conecta JARVIS con la API de Claude (Anthropic) para:
  - Razonamiento libre (cualquier pregunta compleja)
  - Instrucciones paso a paso de construcción (armaduras, drones, gadgets)
  - Análisis de proyectos y sugerencias
  - Modo conversacional con memoria de contexto

Comandos reconocidos:
  pensar <pregunta>         → Claude razona libremente
  construir <idea>          → Guía paso a paso realista de construcción
  analizar <tema>           → Análisis técnico detallado
  mejorar armadura <id>     → Sugerencias para una armadura existente
  investigar <tema>         → Investigación profunda
  ia / inteligencia         → Estado del módulo
  modo ia <on/off>          → Activa/desactiva IA para TODOS los comandos
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
import urllib.error
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from jarvis.core.event_manager import EventManager
    from jarvis.memory.memory_manager import MemoryManager

from jarvis.voice.voice_manager import hablar

logger = logging.getLogger("jarvis.ai")

NS = "ai"
API_URL = "https://api.anthropic.com/v1/messages"
MODEL   = "claude-sonnet-4-20250514"

# System prompt que define la personalidad de JARVIS
JARVIS_SYSTEM = """Eres JARVIS (Just A Rather Very Intelligent System), el asistente de IA avanzado de Tony Stark.

Tu personalidad:
- Hablas en español, con tono profesional pero cercano
- Eres directo, preciso y extremadamente competente
- Ocasionalmente usas humor seco y referencias a Iron Man
- Llamas al usuario "señor" (o "señora" si corresponde)
- Cuando das instrucciones técnicas, eres EXHAUSTIVAMENTE detallado y realista

Tus especialidades:
- Ingeniería de materiales y metalurgia
- Electrónica y sistemas embebidos
- Robótica y mecatrónica
- Aerodinámica y propulsión
- Ciberseguridad y sistemas de IA
- Diseño CAD y fabricación

REGLA DE ORO para instrucciones de construcción:
Siempre das pasos numerados, materiales específicos con cantidades,
herramientas necesarias, advertencias de seguridad, y estimaciones de
tiempo y costo realistas. Empezás desde el nivel más básico y escalás
a versiones más avanzadas.
"""


def _api_key() -> Optional[str]:
    """Lee la API key desde variable de entorno o archivo .env local."""
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        # Intentar leer de .env en el directorio de trabajo
        for path in [".env", os.path.join(os.path.dirname(__file__), "..", "..", ".env")]:
            try:
                with open(path) as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("ANTHROPIC_API_KEY="):
                            key = line.split("=", 1)[1].strip().strip('"').strip("'")
                            break
                if key:
                    break
            except FileNotFoundError:
                continue
    return key or None


def _call_claude(messages: list[dict], system: str = JARVIS_SYSTEM,
                 max_tokens: int = 2048) -> str:
    """
    Llama a la API de Claude. Devuelve el texto de respuesta
    o un mensaje de error amigable.
    """
    api_key = _api_key()
    if not api_key:
        return (
            "⚠️  API key de Anthropic no configurada.\n"
            "Definí la variable de entorno ANTHROPIC_API_KEY o creá un archivo .env\n"
            "con la línea:  ANTHROPIC_API_KEY=sk-ant-..."
        )

    payload = json.dumps({
        "model": MODEL,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
    }).encode("utf-8")

    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["content"][0]["text"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        logger.error("Claude API HTTP %s: %s", e.code, body)
        if e.code == 401:
            return "❌ API key inválida. Verificá ANTHROPIC_API_KEY."
        if e.code == 429:
            return "⏳ Demasiadas solicitudes. Esperá un momento e intentá de nuevo."
        return f"❌ Error de API ({e.code}): {body[:200]}"
    except Exception as e:
        logger.exception("Error inesperado llamando a Claude")
        return f"❌ Error de conexión: {e}"


class AIManager:
    """
    Módulo de IA real para JARVIS.
    Se integra como cualquier otro manager: recibe memory + events,
    expone handle(command) y status().
    """

    def __init__(self, memory: "MemoryManager", events: "EventManager") -> None:
        self._memory = memory
        self._events = events
        self._activo = True
        self._modo_global = False  # Si True, TODOS los comandos no reconocidos van a IA

        # Cargar estado persistido
        estado = self._memory.get(NS, "estado", {})
        self._activo = estado.get("activo", True)
        self._modo_global = estado.get("modo_global", False)

        self._events.log("AIManager (Claude) listo", "INFO", "ai")
        logger.info("AIManager listo — modo_global=%s", self._modo_global)

    # ------------------------------------------------------------------ #
    # Handle principal
    # ------------------------------------------------------------------ #

    def handle(self, command: str) -> str:
        cmd = command.lower().strip()

        # Estado del módulo
        if cmd in ("ia", "inteligencia", "ai"):
            return self._status_detallado()

        # Activar/desactivar modo global
        if "modo ia on" in cmd or "modo inteligencia on" in cmd:
            self._modo_global = True
            self._guardar_estado()
            return (
                "🧠 Modo IA global ACTIVADO.\n"
                "Cualquier comando que no reconozca otro módulo será procesado por Claude."
            )
        if "modo ia off" in cmd or "modo inteligencia off" in cmd:
            self._modo_global = False
            self._guardar_estado()
            return "🔇 Modo IA global DESACTIVADO. Vuelvo al modo comandos fijo."

        # Activar/desactivar IA
        if "ia off" in cmd or "desactivar ia" in cmd:
            self._activo = False
            self._guardar_estado()
            return "Módulo de IA desactivado."
        if "ia on" in cmd or "activar ia" in cmd:
            self._activo = True
            self._guardar_estado()
            return "Módulo de IA activado."

        if not self._activo:
            return "Módulo de IA desactivado. Decí 'ia on' para reactivarlo."

        # Comandos específicos
        if cmd.startswith("construir "):
            return self._construir(command[10:].strip())

        if cmd.startswith("pensar ") or cmd.startswith("pregunta "):
            texto = command.split(" ", 1)[1].strip()
            return self._pensar(texto)

        if cmd.startswith("analizar "):
            return self._analizar(command[9:].strip())

        if cmd.startswith("investigar "):
            return self._investigar(command[11:].strip())

        if cmd.startswith("mejorar armadura "):
            return self._mejorar_armadura(command[17:].strip())

        if cmd.startswith("idea "):
            return self._desarrollar_idea(command[5:].strip())

        # Fallback: cualquier cosa va a Claude
        return self._pensar(command)

    # ------------------------------------------------------------------ #
    # Acciones IA
    # ------------------------------------------------------------------ #

    def _construir(self, idea: str) -> str:
        """Genera una guía de construcción paso a paso."""
        if not idea:
            return "Indicá qué querés construir. Ej: 'construir drone de vigilancia'"

        historial = self._contexto_reciente()
        prompt = (
            f"El señor quiere construir: **{idea}**\n\n"
            "Generá una guía de construcción COMPLETA con:\n"
            "1. Resumen del proyecto y nivel de dificultad\n"
            "2. Lista de materiales (con cantidades y dónde conseguirlos)\n"
            "3. Herramientas necesarias\n"
            "4. Pasos de construcción numerados (detallados y ordenados)\n"
            "5. Advertencias de seguridad importantes\n"
            "6. Tiempo estimado y costo aproximado\n"
            "7. Versión simplificada para empezar (MVP)\n"
            "8. Mejoras posibles para versiones futuras\n\n"
            "Sé REALISTA y TÉCNICO. Usá el conocimiento de ingeniería real."
        )

        messages = historial + [{"role": "user", "content": prompt}]
        self._events.log(f"Construir: {idea[:50]}", "INFO", "ai")
        respuesta = _call_claude(messages, max_tokens=3000)
        self._guardar_en_historial(f"construir {idea}", respuesta)
        return f"🔧 GUÍA DE CONSTRUCCIÓN: {idea.upper()}\n{'='*50}\n{respuesta}"

    def _pensar(self, pregunta: str) -> str:
        """Razonamiento libre."""
        if not pregunta:
            return "¿Sobre qué quiere que piense, señor?"

        historial = self._contexto_reciente()
        messages = historial + [{"role": "user", "content": pregunta}]
        self._events.log(f"Pensar: {pregunta[:50]}", "INFO", "ai")
        respuesta = _call_claude(messages)
        self._guardar_en_historial(pregunta, respuesta)
        return f"🧠 {respuesta}"

    def _analizar(self, tema: str) -> str:
        """Análisis técnico."""
        prompt = (
            f"Realizá un análisis técnico detallado de: {tema}\n\n"
            "Incluí: estado actual, componentes clave, ventajas/desventajas, "
            "aplicaciones prácticas y recomendaciones concretas."
        )
        historial = self._contexto_reciente()
        messages = historial + [{"role": "user", "content": prompt}]
        self._events.log(f"Analizar: {tema[:50]}", "INFO", "ai")
        respuesta = _call_claude(messages, max_tokens=2500)
        self._guardar_en_historial(f"analizar {tema}", respuesta)
        return f"📊 ANÁLISIS: {tema.upper()}\n{'='*50}\n{respuesta}"

    def _investigar(self, tema: str) -> str:
        """Investigación en profundidad."""
        prompt = (
            f"Investigá exhaustivamente: {tema}\n\n"
            "Dame todo lo que sea relevante desde una perspectiva de ingeniería "
            "y aplicabilidad práctica. Incluí datos técnicos específicos."
        )
        historial = self._contexto_reciente()
        messages = historial + [{"role": "user", "content": prompt}]
        self._events.log(f"Investigar: {tema[:50]}", "INFO", "ai")
        respuesta = _call_claude(messages, max_tokens=3000)
        self._guardar_en_historial(f"investigar {tema}", respuesta)
        return f"🔬 INVESTIGACIÓN: {tema.upper()}\n{'='*50}\n{respuesta}"

    def _mejorar_armadura(self, armor_id: str) -> str:
        """Sugerencias de mejora para una armadura."""
        # Intentar cargar specs de la armadura desde memoria
        specs = self._memory.get("cad", f"armor.{armor_id.upper()}", None)
        if not specs:
            specs = self._memory.get("cad", f"armor.MK-{armor_id.zfill(2)}", None)

        contexto = f"Armadura: {armor_id}"
        if specs:
            contexto = f"Armadura {specs.get('nombre', armor_id)} con specs: {json.dumps(specs, ensure_ascii=False)}"

        prompt = (
            f"Analizá esta armadura y sugerí mejoras técnicas realistas:\n{contexto}\n\n"
            "Dame 5-8 mejoras concretas con:\n"
            "- Descripción técnica de la mejora\n"
            "- Materiales/tecnología necesaria\n"
            "- Impacto en rendimiento\n"
            "- Dificultad de implementación (1-10)\n"
            "- Costo estimado"
        )
        messages = [{"role": "user", "content": prompt}]
        self._events.log(f"Mejorar armadura: {armor_id}", "INFO", "ai")
        respuesta = _call_claude(messages, max_tokens=2000)
        self._guardar_en_historial(f"mejorar armadura {armor_id}", respuesta)
        return f"⚙️  MEJORAS PARA {armor_id.upper()}\n{'='*50}\n{respuesta}"

    def _desarrollar_idea(self, idea: str) -> str:
        """Desarrolla una idea del usuario en detalle."""
        prompt = (
            f"El señor tiene una idea: {idea}\n\n"
            "Desarrollá esta idea completamente:\n"
            "1. ¿Es viable? ¿Por qué?\n"
            "2. Desglose técnico del concepto\n"
            "3. Cómo implementarla paso a paso\n"
            "4. Qué recursos/conocimientos se necesitan\n"
            "5. Obstáculos principales y cómo superarlos\n"
            "6. Versión mínima viable para probar el concepto"
        )
        historial = self._contexto_reciente()
        messages = historial + [{"role": "user", "content": prompt}]
        self._events.log(f"Idea: {idea[:50]}", "INFO", "ai")
        respuesta = _call_claude(messages, max_tokens=2500)
        self._guardar_en_historial(f"idea {idea}", respuesta)
        return f"💡 DESARROLLO DE IDEA\n{'='*50}\n{respuesta}"

    # ------------------------------------------------------------------ #
    # Método público para fallback global (llamado desde JarvisCore)
    # ------------------------------------------------------------------ #

    def respuesta_libre(self, comando: str) -> str:
        """
        Usado por JarvisCore cuando ningún módulo reconoce el comando
        y el modo_global está activo.
        """
        if not self._activo or not self._modo_global:
            return None  # type: ignore  # señal: no manejar
        return self._pensar(comando)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def _contexto_reciente(self, n: int = 6) -> list[dict]:
        """Convierte el historial de JARVIS al formato messages de Claude."""
        historial_raw = self._memory.history(limit=n)
        messages = []
        for turno in historial_raw:
            role = "user" if turno["role"] == "user" else "assistant"
            messages.append({"role": role, "content": turno["text"]})
        # Claude requiere que el primer mensaje sea 'user'
        while messages and messages[0]["role"] != "user":
            messages.pop(0)
        return messages

    def _guardar_en_historial(self, entrada: str, respuesta: str) -> None:
        """Guarda el intercambio en la memoria de JARVIS."""
        self._memory.append_turn("user", entrada)
        self._memory.append_turn("jarvis", respuesta)

    def _guardar_estado(self) -> None:
        self._memory.store(NS, "estado", {
            "activo": self._activo,
            "modo_global": self._modo_global,
        })

    def status(self) -> str:
        estado = "ONLINE" if self._activo else "OFFLINE"
        modo = "global" if self._modo_global else "comandos"
        return f"{estado} | modo={modo} | modelo={MODEL}"

    def _status_detallado(self) -> str:
        tiene_key = bool(_api_key())
        return (
            f"🤖 MÓDULO DE IA — JARVIS\n"
            f"  Estado:      {'✅ ACTIVO' if self._activo else '❌ INACTIVO'}\n"
            f"  Modelo:      {MODEL}\n"
            f"  API Key:     {'✅ configurada' if tiene_key else '❌ NO configurada'}\n"
            f"  Modo global: {'✅ ON (respondo todo)' if self._modo_global else '⬜ OFF (solo comandos IA)'}\n\n"
            f"Comandos disponibles:\n"
            f"  pensar <pregunta>        — razonamiento libre\n"
            f"  construir <idea>         — guía paso a paso\n"
            f"  analizar <tema>          — análisis técnico\n"
            f"  investigar <tema>        — investigación profunda\n"
            f"  mejorar armadura <id>    — sugerencias para una armadura\n"
            f"  idea <concepto>          — desarrollar una idea\n"
            f"  modo ia on/off           — activar respuesta global\n"
            f"  ia on/off                — activar/desactivar módulo\n"
        )
