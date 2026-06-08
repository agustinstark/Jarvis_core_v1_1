"""
memory_manager.py — Capa de memoria persistente de JARVIS.

Capa fina sobre SQLite que ofrece:
  - KV genérico (store/get/list/delete)
  - Historial de conversación
  - Contexto por namespace (para que los módulos no se pisen)

Una sola BD para todo, pero cada módulo usa su prefijo.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime
from typing import Any, Optional

logger = logging.getLogger("jarvis.memory")


class MemoryManager:
    """Memoria persistente thread-safe (SQLite + WAL)."""

    def __init__(self, db_path: str = "jarvis.db") -> None:
        self.db_path = db_path
        # check_same_thread=False + Lock manual -> varios módulos pueden leer
        # a la vez sin pelearse.
        self._conn = sqlite3.connect(
            db_path, check_same_thread=False, isolation_level=None
        )
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.Lock()
        self._init_schema()
        logger.info("MemoryManager listo (db=%s)", db_path)

    # ------------------------------------------------------------------ #
    # Schema
    # ------------------------------------------------------------------ #

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS kv (
                    namespace TEXT NOT NULL,
                    key       TEXT NOT NULL,
                    value     TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (namespace, key)
                );

                CREATE TABLE IF NOT EXISTS conversation (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    role      TEXT NOT NULL,    -- 'user' | 'jarvis' | 'system'
                    text      TEXT NOT NULL,
                    ts        TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    level     TEXT NOT NULL,
                    source    TEXT NOT NULL,
                    text      TEXT NOT NULL,
                    ts        TEXT NOT NULL
                );
                """
            )

    # ------------------------------------------------------------------ #
    # KV API
    # ------------------------------------------------------------------ #

    def store(self, namespace: str, key: str, value: Any) -> None:
        """Guarda un valor (se serializa a JSON)."""
        payload = json.dumps(value, ensure_ascii=False)
        ts = datetime.utcnow().isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO kv(namespace, key, value, updated_at) VALUES (?,?,?,?) "
                "ON CONFLICT(namespace, key) DO UPDATE SET value=excluded.value, "
                "updated_at=excluded.updated_at",
                (namespace, key, payload, ts),
            )

    def get(self, namespace: str, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM kv WHERE namespace=? AND key=?",
                (namespace, key),
            ).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except (json.JSONDecodeError, TypeError):
            return default

    def list_keys(self, namespace: str, prefix: str = "") -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT key FROM kv WHERE namespace=? AND key LIKE ? ORDER BY key",
                (namespace, f"{prefix}%"),
            ).fetchall()
        return [r[0] for r in rows]

    def delete(self, namespace: str, key: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM kv WHERE namespace=? AND key=?", (namespace, key)
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------ #
    # Conversation history
    # ------------------------------------------------------------------ #

    def append_turn(self, role: str, text: str) -> None:
        ts = datetime.utcnow().isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO conversation(role, text, ts) VALUES (?,?,?)",
                (role, text, ts),
            )

    def history(self, limit: int = 20) -> list[dict[str, str]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, text, ts FROM conversation ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"role": r[0], "text": r[1], "ts": r[2]} for r in reversed(rows)]

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #

    def close(self) -> None:
        with self._lock:
            self._conn.close()
        logger.info("MemoryManager cerrado.")
