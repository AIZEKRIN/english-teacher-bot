"""Персистентное FSM-хранилище на SQLite.

Состояния игр/диалогов переживают рестарты и автодеплои (каждые 5 мин),
в отличие от MemoryStorage. Одна таблица fsm_states, тот же файл базы.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)


class SQLiteStorage(BaseStorage):
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def init(self) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(text(
                "CREATE TABLE IF NOT EXISTS fsm_states ("
                "bot_id INTEGER NOT NULL, chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, "
                "state TEXT, data TEXT NOT NULL DEFAULT '{}', "
                "PRIMARY KEY (bot_id, chat_id, user_id))"
            ))

    @staticmethod
    def _key(key: StorageKey) -> dict:
        return {"b": key.bot_id, "c": key.chat_id, "u": key.user_id}

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        value = state.state if isinstance(state, State) else state
        async with self._engine.begin() as conn:
            await conn.execute(text(
                "INSERT INTO fsm_states (bot_id, chat_id, user_id, state, data) "
                "VALUES (:b, :c, :u, :s, '{}') "
                "ON CONFLICT(bot_id, chat_id, user_id) DO UPDATE SET state=:s"
            ), {**self._key(key), "s": value})

    async def get_state(self, key: StorageKey) -> str | None:
        async with self._engine.connect() as conn:
            row = (await conn.execute(text(
                "SELECT state FROM fsm_states WHERE bot_id=:b AND chat_id=:c AND user_id=:u"
            ), self._key(key))).first()
        return row[0] if row else None

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=False, default=str)
        async with self._engine.begin() as conn:
            await conn.execute(text(
                "INSERT INTO fsm_states (bot_id, chat_id, user_id, state, data) "
                "VALUES (:b, :c, :u, NULL, :d) "
                "ON CONFLICT(bot_id, chat_id, user_id) DO UPDATE SET data=:d"
            ), {**self._key(key), "d": payload})

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        async with self._engine.connect() as conn:
            row = (await conn.execute(text(
                "SELECT data FROM fsm_states WHERE bot_id=:b AND chat_id=:c AND user_id=:u"
            ), self._key(key))).first()
        if not row or not row[0]:
            return {}
        try:
            return json.loads(row[0])
        except ValueError:
            logger.warning("FSM: битые данные для %s, сброс", self._key(key))
            return {}

    async def close(self) -> None:
        pass  # engine закрывается в main shutdown
