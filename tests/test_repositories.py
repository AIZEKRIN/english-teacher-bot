"""Тесты слоя данных: DuelRepository, MemoryRepository, PlacementRepository.

Проверяем чистый SQL-слой на реальной in-memory БД: выборку, атомарный
захват дуэли, парсинг JSON-опций, upsert-логику памяти и размещения уровня.
"""
from datetime import datetime

import pytest

from src.infrastructure.db.models.test_orm import TestORM
from src.infrastructure.db.repositories.duel_repository import DuelRepository
from src.infrastructure.db.repositories.memory_repository import MemoryRepository
from src.infrastructure.db.repositories.placement_repository import PlacementRepository

pytestmark = pytest.mark.asyncio


# ─── DuelRepository ───

async def test_get_random_tests_parses_options(session):
    session.add(TestORM(lesson_id=1, question="Q1", options=["a", "b", "c", "d"],
                        correct=2, difficulty=1, source="seed"))
    # options, сохранённые как JSON-строка (legacy-формат) — тоже должно распарситься.
    session.add(TestORM(lesson_id=1, question="Q2", options='["x","y"]',
                        correct=1, difficulty=1, source="seed"))
    await session.commit()

    items = await DuelRepository(session).get_random_tests(limit=10)
    by_q = {i["question"]: i for i in items}
    assert by_q["Q1"]["options"] == ["a", "b", "c", "d"]
    assert by_q["Q2"]["options"] == ["x", "y"]
    assert by_q["Q1"]["correct"] == 2


async def test_find_waiting_excludes_self_and_stale(session):
    repo = DuelRepository(session)
    fresh = await repo.create(100, [{"q": 1}])
    stale = await repo.create(300, [{"q": 1}])
    stale.created_at = datetime(2000, 1, 1)  # «зависшая» дуэль
    await session.commit()

    found = await repo.find_waiting(exclude_user_id=200)
    assert found is not None and found.id == fresh.id
    assert await repo.find_waiting(exclude_user_id=100) is None  # свою не находим


async def test_try_join_is_atomic(session):
    repo = DuelRepository(session)
    duel = await repo.create(100, [{"q": 1}])
    await session.commit()

    assert await repo.try_join(duel.id, 200) is True
    await session.commit()
    refreshed = await repo.get_by_id(duel.id)
    assert refreshed.status == "active" and refreshed.player2_id == 200
    assert await repo.try_join(duel.id, 300) is False  # уже занята

    assert await repo.try_join(duel.id, 100) is False  # автор не может зайти в свою


async def test_active_user_duels_and_wins(session):
    repo = DuelRepository(session)
    duel = await repo.create(100, [{"q": 1}])
    duel.status = "active"
    duel.player2_id = 200
    duel.winner_id = 200
    await session.commit()

    assert [d.id for d in await repo.get_active()] == [duel.id]
    assert [d.id for d in await repo.get_user_duels(100)] == [duel.id]
    assert [d.id for d in await repo.get_user_duels(200)] == [duel.id]
    assert await repo.count_wins(200) == 1
    assert await repo.count_wins(100) == 0


# ─── MemoryRepository ───

async def test_memory_set_creates_then_updates(session):
    repo = MemoryRepository(session)
    await repo.set(1, "goal", "B2")
    await session.commit()
    await repo.set(1, "goal", "C1")  # ветка обновления существующего
    await session.commit()

    rows = await repo.get_all(1)
    assert len(rows) == 1 and rows[0].value == "C1"


# ─── PlacementRepository ───

async def test_placement_save_creates_then_updates(session):
    repo = PlacementRepository(session)
    await repo.save(1, "A2", 5, 12, 60, {"grammar": 50})
    await session.commit()
    assert (await repo.get(1)).cefr_level == "A2"

    await repo.save(1, "B1", 9, 12, 75, {"grammar": 80})  # ветка обновления
    await session.commit()
    updated = await repo.get(1)
    assert updated.cefr_level == "B1" and updated.score == 9
