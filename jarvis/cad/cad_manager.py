"""
cad_manager.py — Módulo CAD: catálogo de armaduras + generación de planos SVG.

Funcionalidad:
  - Catálogo seed de armaduras Mark I..LXXXV (Iron Man-like) con specs.
  - Diseño custom: tú le das specs, él lo guarda.
  - Generación de plano SVG básico (vista frontal con anotaciones).
  - Los SVG se guardan en /workspace/planos/ (auto-creado).
  - Comandos: armaduras, armadura mark <N>, diseñar armadura, plano <id>, listar planos.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from jarvis.core.event_manager import EventManager
    from jarvis.memory.memory_manager import MemoryManager

from jarvis.voice.voice_manager import hablar

logger = logging.getLogger("jarvis.cad")

NS = "cad"
PLANS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "planos")


def _mk_armor_seed(mark: int) -> dict:
    """Genera specs pseudo-realistas para una armadura Mark N (1..85)."""
    return {
        "id": f"MK-{mark:02d}",
        "nombre": f"Mark {mark}",
        "material_principal": "aleación de titanio y oro" if mark >= 6 else "acero reforzado",
        "peso_kg": 35 + (mark * 0.8) if mark > 5 else 90 - (mark * 5),
        "energia_kw": 2.5 + (mark * 0.4),
        "blindaje": min(100, 30 + mark),
        "sistemas": [
            "vuelo asistido",
            "reactor ARC" if mark >= 3 else "reactor palladio",
            "HUD integrado",
            "IA de combate" if mark >= 7 else "asistente de vuelo",
        ],
        "color_primario": "#c0392b",
        "color_secundario": "#f1c40f",
    }


class CADManager:
    def __init__(self, memory: "MemoryManager", events: "EventManager") -> None:
        self._memory = memory
        self._events = events
        os.makedirs(PLANS_DIR, exist_ok=True)
        self._init_catalogo()
        self._events.log("CADManager listo", "INFO", "cad")

    def _init_catalogo(self) -> None:
        if self._memory.list_keys(NS, "armor."):
            return
        # Seed con 3 marks representativas (no hace falta cargar las 85 en RAM)
        for mark in (3, 7, 42, 50, 85):
            data = _mk_armor_seed(mark)
            self._memory.store(NS, f"armor.{data['id']}", data)
        self._events.log("Catálogo de armaduras inicializado (MK-03,07,42,50,85)", "INFO", "cad")

    def status(self) -> str:
        n = len(self._memory.list_keys(NS, "armor."))
        planos = len([f for f in os.listdir(PLANS_DIR) if f.endswith(".svg")])
        return f"armaduras={n} | planos={planos}"

    def handle(self, command: str) -> str:
        cmd = command.lower().strip()
        try:
            if "armaduras" in cmd and "diseñar" not in cmd:
                return self._listar_armaduras()
            if cmd.startswith("armadura mark") or cmd.startswith("armadura mk"):
                return self._detalle_armadura(cmd)
            if cmd.startswith("diseñar armadura") or cmd.startswith("disenar armadura"):
                return self._diseñar_custom(cmd)
            if cmd.startswith("plano"):
                return self._generar_plano(cmd)
            if "listar planos" in cmd:
                return self._listar_planos()
            return "Comando CAD no reconocido. Prueba: armaduras, armadura mark 42, diseñar armadura <nombre>, plano MK-42."
        except Exception as e:
            self._events.log(f"Error en cad.handle: {e}", "ERROR", "cad")
            return f"Error en CAD: {e}"

    # ------------------------------------------------------------------ #

    def _listar_armaduras(self) -> str:
        keys = self._memory.list_keys(NS, "armor.")
        if not keys:
            return "No hay armaduras en el catálogo."
        lineas = [f"Catálogo de armaduras ({len(keys)}):"]
        for k in keys:
            data = self._memory.get(NS, k, {})
            lineas.append(
                f"  - {data.get('id', k)}: {data.get('nombre', '?')} | "
                f"peso {data.get('peso_kg', '?')}kg | "
                f"blindaje {data.get('blindaje', '?')}/100"
            )
        return "\n".join(lineas)

    def _detalle_armadura(self, cmd: str) -> str:
        partes = cmd.split()
        if len(partes) < 3:
            return "Uso: armadura mark <N>"
        try:
            mark = int(partes[-1])
        except ValueError:
            return f"Número de mark inválido: {partes[-1]}"
        aid = f"MK-{mark:02d}"
        data = self._memory.get(NS, f"armor.{aid}")
        if not data:
            # Generar on-demand y guardar
            data = _mk_armor_seed(mark)
            self._memory.store(NS, f"armor.{aid}", data)
            self._events.log(f"Armadura {aid} generada on-demand", "INFO", "cad")
        sistemas = "\n    - ".join(data.get("sistemas", []))
        return (
            f"Armadura {data['nombre']} ({data['id']}):\n"
            f"  Material:     {data['material_principal']}\n"
            f"  Peso:         {data['peso_kg']} kg\n"
            f"  Energía:      {data['energia_kw']} kW\n"
            f"  Blindaje:     {data['blindaje']}/100\n"
            f"  Sistemas:\n    - {sistemas}\n"
            f"  Colores:      {data['color_primario']} / {data['color_secundario']}"
        )

    def _diseñar_custom(self, cmd: str) -> str:
        # Sintaxis minimal: diseñar armadura <nombre> peso <kg> blindaje <0-100> energia <kw>
        partes = cmd.split()
        if len(partes) < 2:
            return "Uso: diseñar armadura <nombre>"
        nombre = partes[2] if len(partes) >= 3 else f"CUSTOM-{datetime.utcnow().strftime('%H%M%S')}"
        aid = nombre.upper().replace(" ", "-")
        # Specs por defecto (se pueden refinar con flags extras; aquí dejamos algo sensato)
        data = {
            "id": aid,
            "nombre": nombre,
            "material_principal": "aleación experimental",
            "peso_kg": 50.0,
            "energia_kw": 8.0,
            "blindaje": 75,
            "sistemas": ["vuelo asistido", "reactor ARC", "HUD integrado"],
            "color_primario": "#34495e",
            "color_secundario": "#ecf0f1",
        }
        self._memory.store(NS, f"armor.{aid}", data)
        self._events.log(f"Armadura custom diseñada: {aid}", "INFO", "cad")
        hablar(f"Armadura {nombre} diseñada y guardada.")
        return f"✅ Armadura custom '{nombre}' ({aid}) guardada. Usa 'plano {aid}' para generarlo."

    # ------------------------------------------------------------------ #

    def _generar_plano(self, cmd: str) -> str:
        partes = cmd.split()
        if len(partes) < 2:
            return "Uso: plano <id>  (ej. plano MK-42)"
        aid = partes[1].upper()
        data = self._memory.get(NS, f"armor.{aid}")
        if not data:
            return f"Armadura '{aid}' no existe. Usa 'armaduras' para ver el catálogo."
        svg = self._render_svg(data)
        path = os.path.join(PLANS_DIR, f"{aid}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)
        self._events.log(f"Plano SVG generado: {path}", "INFO", "cad")
        hablar(f"Plano {aid} generado. Guardado en planos.")
        return f"✅ Plano generado: {path}"

    def _listar_planos(self) -> str:
        try:
            archivos = sorted(f for f in os.listdir(PLANS_DIR) if f.endswith(".svg"))
        except FileNotFoundError:
            return "Directorio de planos no existe."
        if not archivos:
            return "No hay planos generados. Usa 'plano <id>'."
        lineas = [f"Planos disponibles ({len(archivos)}):"]
        for a in archivos:
            lineas.append(f"  - {a}")
        return "\n".join(lineas)

    # ------------------------------------------------------------------ #
    # Renderizado SVG (vista frontal estilizada)
    # ------------------------------------------------------------------ #

    def _render_svg(self, data: dict) -> str:
        w, h = 800, 1000
        c1 = data.get("color_primario", "#c0392b")
        c2 = data.get("color_secundario", "#f1c40f")
        # Figura humanoide esquemática con casco, torso, brazos, piernas
        # Coordenadas base
        cx = w // 2
        head_r = 80
        head_cy = 140
        body_top = head_cy + head_r + 10
        body_bottom = 700
        shoulder_w = 260
        torso_w = 200
        hip_w = 180
        # Máscara del casco
        helmet = f'''
        <ellipse cx="{cx}" cy="{head_cy}" rx="{head_r}" ry="{head_r + 10}"
                 fill="{c1}" stroke="#000" stroke-width="3"/>
        <path d="M {cx - head_r + 5} {head_cy - 10}
                 Q {cx} {head_cy - 50} {cx + head_r - 5} {head_cy - 10}
                 L {cx + head_r - 20} {head_cy + 30}
                 L {cx - head_r + 20} {head_cy + 30} Z"
              fill="{c2}" stroke="#000" stroke-width="2"/>
        <rect x="{cx - 10}" y="{head_cy + 5}" width="20" height="30" fill="#000"/>
        '''
        # Torso (con reactor en el centro)
        torso = f'''
        <path d="M {cx - torso_w // 2} {body_top}
                 L {cx + torso_w // 2} {body_top}
                 L {cx + shoulder_w // 2} {body_top + 40}
                 L {cx + hip_w // 2} {body_bottom}
                 L {cx - hip_w // 2} {body_bottom}
                 L {cx - shoulder_w // 2} {body_top + 40} Z"
              fill="{c1}" stroke="#000" stroke-width="3"/>
        <circle cx="{cx}" cy="{body_top + 200}" r="35"
                fill="{c2}" stroke="#000" stroke-width="3"/>
        <circle cx="{cx}" cy="{body_top + 200}" r="20" fill="none" stroke="#000" stroke-width="2"/>
        '''
        # Brazos
        arm_l = f'''
        <path d="M {cx - shoulder_w // 2} {body_top + 40}
                 L {cx - shoulder_w // 2 - 20} {body_top + 250}
                 L {cx - shoulder_w // 2 - 5} {body_top + 260}
                 L {cx - torso_w // 2} {body_top + 50} Z"
              fill="{c1}" stroke="#000" stroke-width="3"/>
        '''
        arm_r = arm_l.replace("L {cx - shoulder_w // 2}", "L {cx + shoulder_w // 2}").replace(
            "- shoulder_w // 2 - 20", "+ shoulder_w // 2 + 20"
        ).replace("- shoulder_w // 2 - 5", "+ shoulder_w // 2 + 5").replace(
            "- torso_w // 2", "+ torso_w // 2"
        )
        # Piernas
        leg_l = f'''
        <path d="M {cx - hip_w // 2} {body_bottom}
                 L {cx - 20} {body_bottom}
                 L {cx - 30} {h - 60}
                 L {cx - hip_w // 2 + 10} {h - 60} Z"
              fill="{c1}" stroke="#000" stroke-width="3"/>
        '''
        leg_r = f'''
        <path d="M {cx + 20} {body_bottom}
                 L {cx + hip_w // 2} {body_bottom}
                 L {cx + hip_w // 2 - 10} {h - 60}
                 L {cx + 30} {h - 60} Z"
              fill="{c1}" stroke="#000" stroke-width="3"/>
        '''
        # Anotaciones (ficha técnica a la derecha)
        annotations = f'''
        <g font-family="monospace" font-size="14" fill="#000">
          <text x="600" y="120" font-size="22" font-weight="bold">{data['id']}</text>
          <text x="600" y="150">{data['nombre']}</text>
          <text x="600" y="190">Material:  {data['material_principal']}</text>
          <text x="600" y="215">Peso:      {data['peso_kg']} kg</text>
          <text x="600" y="240">Energía:   {data['energia_kw']} kW</text>
          <text x="600" y="265">Blindaje:  {data['blindaje']}/100</text>
          <text x="600" y="305" font-weight="bold">Sistemas:</text>
        '''
        y0 = 330
        for s in data.get("sistemas", []):
            annotations += f'<text x="600" y="{y0}">• {s}</text>\n'
            y0 += 22
        annotations += "</g>\n"

        # Marco y título
        chrome = f'''
        <rect x="10" y="10" width="{w - 20}" height="{h - 20}"
              fill="none" stroke="#000" stroke-width="3"/>
        <text x="{cx}" y="40" text-anchor="middle"
              font-family="monospace" font-size="20" font-weight="bold">
          JARVIS // BLUEPRINT // {data['id']}
        </text>
        <text x="{cx}" y="{h - 25}" text-anchor="middle"
              font-family="monospace" font-size="12" fill="#555">
          Generado {datetime.utcnow().isoformat()} — JARVIS Core v1.0
        </text>
        '''

        svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <rect width="{w}" height="{h}" fill="#fafafa"/>
  {chrome}
  {helmet}
  {torso}
  {arm_l}
  {arm_r}
  {leg_l}
  {leg_r}
  {annotations}
</svg>
'''
        return svg
