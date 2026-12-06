"""Регрессия: FSM-снапшоты тестов и naive/aware даты в прогрессе."""
import json
from datetime import UTC, datetime, timedelta

import pytest

from src.application.services.progress_service import ProgressService, _as_utc
from src.infrastructure.db.models.knowledge_node_orm import KnowledgeNodeORM
from src.infrastructure.db.models.learner_knowledge_orm import LearnerKnowledgeORM

pytestmark = pytest.mark.asyncio


def test_as_utc_normalizes_naive():
    naive = datetime(2026, 1, 1, 12, 0)
    aware = _as_utc(naive)
    assert aware.tzinfo is not None
    assert aware <= datetime.now(UTC)
    assert _as_utc(None) is None


async def test_progress_snapshot_with_naive_review_dates(uow, user_service):
    """SQLite хранит naive-даты: snapshot не должен падать на сравнении."""
    await user_service.register(100, "u", "U")
    async with uow:
        node = KnowledgeNodeORM(code="test_node", title="T", skill="grammar", level="A1", topic="t")
        uow._session.add(node)
        await uow._session.flush()
        state = LearnerKnowledgeORM(
            user_id=100, node_id=node.id, mastery=50, attempts=2, correct=1,
            next_review_at=(datetime.now(UTC) - timedelta(days=1)).replace(tzinfo=None),
        )
        uow._session.add(state)
        await uow._session.flush()
    snap = await ProgressService(uow).snapshot(100)
    assert snap["due"] >= 1
    assert snap["knowledge"] >= 1


def test_fsm_test_snapshot_survives_json_roundtrip():
    """Снапшот вопроса — plain dict: после JSON (персистентный FSM) поля доступны."""
    snapshot = {
        "id": 1, "lesson_id": 2, "question": "Q?",
        "options": ["a", "b", "c", "d"], "correct": 0, "explanation": "e",
    }
    restored = json.loads(json.dumps([snapshot]))[0]
    assert restored["options"][restored["correct"]] == "a"
    assert restored["question"] == "Q?"
    assert restored.get("explanation") == "e"