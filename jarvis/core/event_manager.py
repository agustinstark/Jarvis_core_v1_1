"""
event_manager.py — Registro de eventos del sistema.

Combina logging estándar (consola) con persistencia en SQLite (vía MemoryManager).
Cualquier módulo puede llamar log() y el evento queda registrado y consultable.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from jarvis.memory.memory_manager import MemoryManager

logger = logging.getLogger("jarvis.events")

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_LEVEL_RANK = {l: i for i, l in enumerate(LEVELS)}


class EventManager:
    def __init__(self, memory: "MemoryManager", min_level: str = "INFO") -> None:
        self._memory = memory
        self._min_level = min_level.upper()
        if self._min_level not in _LEVEL_RANK:
            raise ValueError(f"min_level debe ser uno de {LEVELS}")
        logger.info("EventManager listo (min_level=%s)", self._min_level)

    # ------------------------------------------------------------------ #
    def log(
        self,
        text: str,
        level: str = "INFO",
        source: str = "core",
    ) -> None:
        """Registra un evento. Lo pasa al logger de Python Y a SQLite."""
        level = level.upper()
        if level not in _LEVEL_RANK:
            level = "INFO"
        if _LEVEL_RANK[level] < _LEVEL_RANK[self._min_level]:
            return
        ts = datetime.utcnow().isoformat()
        # 1) logger estándar (consola / archivo / lo que configures arriba)
        log_fn = {
            "DEBUG": logger.debug,
            "INFO": logger.info,
            "WARNING": logger.warning,
            "ERROR": logger.error,
            "CRITICAL": logger.critical,
        }[level]
        log_fn("[%s] %s", source, text)
        # 2) persistencia
        try:
            with self._memory._lock:  # noqa: SLF001 - uso interno acordado
                self._memory._conn.execute(  # noqa: SLF001
                    "INSERT INTO events(level, source, text, ts) VALUES (?,?,?,?)",
                    (level, source, text, ts),
                )
        except Exception as e:  # no romper el bucle por un fallo de log
            logger.error("No se pudo persistir evento: %s", e)

    # ------------------------------------------------------------------ #
    def query(
        self,
        level: Optional[str] = None,
        source: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, str]]:
        """Lee los últimos eventos (para mostrar en pantalla o debug)."""
        sql = "SELECT level, source, text, ts FROM events WHERE 1=1"
        params: list[object] = []
        if level:
            sql += " AND level=?"
            params.append(level.upper())
        if source:
            sql += " AND source=?"
            params.append(source)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._memory._lock:
            rows = self._memory._conn.execute(sql, tuple(params)).fetchall()
        return [
            {"level": r[0], "source": r[1], "text": r[2], "ts": r[3]} for r in rows
        ]
