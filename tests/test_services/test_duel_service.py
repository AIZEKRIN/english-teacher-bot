"""Тесты DuelService: создание, ответы, сдача."""
from unittest.mock import patch

import pytest

from src.infrastructure.db.models.duel_orm import DuelORM


pytestmark = pytest.mark.asyncio


FAKE_QUESTIONS = [
    {"question": "Q1", "options": ["a", "b", "c", "d"], "correct": 0, "explanation": "e1"},
    {"question": "Q2", "options": ["a", "b", "c", "d"], "correct": 1, "explanation": "e2"},
    {"question": "Q3", "options": ["a", "b", "c", "d"], "correct": 2, "explanation": "e3"},
]


# ═══════════════════════════════════════════════
# Создание
# ═══════════════════════════════════════════════
async def test_create_duel_ok(uow, duel_service):
    with patch.object(uow.duels, "get_random_tests", return_value=FAKE_QUESTIONS):
        result = await duel_service.create_duel(user_id=100)
    assert "error" not in result
    assert result["status"] == "waiting"
    assert result["total"] == 3
    assert isinstance(result["duel_id"], int)


async def test_create_duel_not_enough_questions(uow, duel_service):
    with patch.object(uow.duels, "get_random_tests", return_value=[FAKE_QUESTIONS[0]]):
        result = await duel_service.create_duel(user_id=100)
    assert "error" in result


# ═══════════════════════════════════════════════
# Поиск ожидающих
# ═══════════════════════════════════════════════
async def test_find_waiting_empty(uow, duel_service):
    with patch.object(uow.duels, "find_waiting", return_value=None):
        result = await duel_service.find_waiting_duel(user_id=100)
    assert result is None


# ═══════════════════════════════════════════════
# Ответы и финиш
# ═══════════════════════════════════════════════
async def _make_active_duel(uow, session, p1=100, p2=200, questions=None):
    """Утилита: создаёт активную дуэль с обоими игроками в БД."""
    questions = questions or FAKE_QUESTIONS
    with patch.object(uow.duels, "get_random_tests", return_value=questions):
        # создаём через сервис, чтобы всё было как в проде
        from src.application.services.duel_service import DuelService
        svc = DuelService(uow)
        created = await svc.create_duel(p1)
        duel_id = created["duel_id"]

    # Активируем: прописываем p2 и status
    duel = await uow.duels.get_by_id(duel_id)
    duel.player2_id = p2
    duel.status = "active"
    await session.commit()
    return duel_id


async def test_submit_answer_correct(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session)
    result = await duel_service.submit_answer(
        duel_id=duel_id, user_id=100, question_num=0, answer_idx=0,
    )
    assert "error" not in result
    assert result["correct"] is True
    assert result["my_score"] == 1
    assert result["question_num"] == 0


async def test_submit_answer_wrong_index(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session)
    result = await duel_service.submit_answer(
        duel_id=duel_id, user_id=100, question_num=0, answer_idx=3,
    )
    assert result["correct"] is False
    assert result["my_score"] == 0


async def test_submit_answer_out_of_order(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session)
    # сначала пропускаем вопрос 0, пробуем сразу 1
    result = await duel_service.submit_answer(
        duel_id=duel_id, user_id=100, question_num=1, answer_idx=0,
    )
    assert "error" in result


async def test_submit_answer_duel_finished(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session)
    # Прогоняем оба игрока через все 3 вопроса
    for q in range(3):
        await duel_service.submit_answer(duel_id, 100, q, 0)
        await duel_service.submit_answer(duel_id, 200, q, 0)
    # Дуэль должна быть finished
    duel = await uow.duels.get_by_id(duel_id)
    assert duel.status == "finished"
    # Пробуем ещё раз
    result = await duel_service.submit_answer(duel_id, 100, 3, 0)
    assert "error" in result


# ═══════════════════════════════════════════════
# Сдача
# ═══════════════════════════════════════════════
async def test_forfeit_gives_win_to_opponent(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session, p1=100, p2=200)
    result = await duel_service.forfeit(duel_id, user_id=100)
    assert result is not None
    assert result["winner_id"] == 200
    assert result["loser_id"] == 100
    duel = await uow.duels.get_by_id(duel_id)
    assert duel.status == "finished"
    assert duel.winner_id == 200


async def test_forfeit_wrong_user(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session, p1=100, p2=200)
    result = await duel_service.forfeit(duel_id, user_id=999)
    assert result is None


async def test_end_duel_cancel_waiting(uow, session, duel_service):
    # Ждущая дуэль
    with patch.object(uow.duels, "get_random_tests", return_value=FAKE_QUESTIONS):
        created = await duel_service.create_duel(user_id=100)
    duel_id = created["duel_id"]

    result = await duel_service.end_duel(duel_id, user_id=100)
    assert result.get("cancelled") is True


# ═══════════════════════════════════════════════
# Таймауты
# ═══════════════════════════════════════════════
async def test_apply_timeouts_marks_both(uow, session, duel_service):
    duel_id = await _make_active_duel(uow, session, p1=100, p2=200)
    # Никто не ответил → таймаут
    result = await duel_service.apply_timeouts(duel_id, q_num=0)
    assert result["changed"] is True
    assert 100 in result["timed_out"]
    assert 200 in result["timed_out"]

    duel = await uow.duels.get_by_id(duel_id)
    assert duel.p1_answers == [-1]
    assert duel.p2_answers == [-1]