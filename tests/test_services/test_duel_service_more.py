"""Тесты DuelService (дополнение): join, deadline, recovery, end_duel.

Дополняет test_duel_service.py — покрывает неоттестированные ветки
жизненного цикла дуэли (захват ожидающей, дедлайн вопроса, восстановление
просроченных, чтение полной дуэли, завершение из списка).
"""
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from src.application.services.duel_service import DuelService

pytestmark = pytest.mark.asyncio

FAKE_QUESTIONS = [
    {"question": "Q1", "options": ["a", "b", "c", "d"], "correct": 0, "explanation": "e1"},
    {"question": "Q2", "options": ["a", "b", "c", "d"], "correct": 1, "explanation": "e2"},
    {"question": "Q3", "options": ["a", "b", "c", "d"], "correct": 2, "explanation": "e3"},
]


async def _make_waiting(uow, p1: int = 100):
    with patch.object(uow.duels, "get_random_tests", return_value=FAKE_QUESTIONS):
        return await DuelService(uow).create_duel(p1)


async def _make_active(uow, p1: int = 100, p2: int = 200) -> int:
    created = await _make_waiting(uow, p1)
    duel_id = created["duel_id"]
    async with uow:
        duel = await uow.duels.get_by_id(duel_id)
        duel.player2_id = p2
        duel.status = "active"
    return duel_id


async def test_find_waiting_duel_joins(uow):
    created = await _make_waiting(uow, p1=100)
    found = await DuelService(uow).find_waiting_duel(200)
    assert found is not None
    assert found["duel_id"] == created["duel_id"]
    assert found["opponent_id"] == 100
    duel = await uow.duels.get_by_id(created["duel_id"])
    assert duel.status == "active" and duel.player2_id == 200


async def test_find_waiting_duel_none_when_empty(uow):
    assert await DuelService(uow).find_waiting_duel(100) is None


async def test_set_question_deadline(uow):
    duel_id = await _make_active(uow)
    await DuelService(uow).set_question_deadline(duel_id, 0, 15)
    duel = await uow.duels.get_by_id(duel_id)
    assert duel.question_deadline_at is not None


async def test_recover_expired_advances(uow):
    duel_id = await _make_active(uow)
    async with uow:
        duel = await uow.duels.get_by_id(duel_id)
        duel.question_deadline_at = (datetime.now(UTC) - timedelta(minutes=1)).replace(tzinfo=None)

    results = await DuelService(uow).recover_expired()
    assert results and results[0]["duel_id"] == duel_id
    duel = await uow.duels.get_by_id(duel_id)
    assert duel.p1_answers == [-1] and duel.p2_answers == [-1]  # таймаут обоим


async def test_get_duel_full_returns_questions_and_answers(uow):
    duel_id = await _make_active(uow)
    full = await DuelService(uow).get_duel_full(duel_id)
    assert full is not None
    assert full["questions"] == FAKE_QUESTIONS
    assert full["p1_answers"] == [] and full["p2_answers"] == []


async def test_end_duel_active_forfeits(uow):
    duel_id = await _make_active(uow, p1=100, p2=200)
    result = await DuelService(uow).end_duel(duel_id, user_id=100)
    assert result.get("forfeit") is True
    assert result["winner_id"] == 200
