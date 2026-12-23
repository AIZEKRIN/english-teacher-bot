"""Тесты онбординг-демо (голосовой челлендж): распознавание, оценка, стрик стадии.

STT и конвертация аудио — под моками; user_service реальный (XP + стадия онбординга).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services import onboarding_service as ob
from src.application.services.user_service import UserService
from src.application.unit_of_work import UnitOfWork
from src.presentation.handlers import onboarding as onb

USER_ID = 100


def _message(user_id: int = USER_ID, voice: bool = True) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    msg.voice = SimpleNamespace(file_id="f") if voice else None
    msg.bot = MagicMock()
    msg.bot.get_file = AsyncMock(return_value=SimpleNamespace(file_path="p"))
    msg.bot.download_file = AsyncMock()
    return msg


def _fsm(user_id: int = USER_ID) -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=user_id, user_id=user_id))


def _stt(text="I thought the thought through.", source="local"):
    svc = MagicMock()
    svc.transcribe = AsyncMock(return_value=(text, source))
    return svc


def test_safe_unlink_ignores_missing_file():
    onb._safe_unlink("Z:/definitely/not/here.txt")  # не должно бросить


async def test_demo_check_scores_sets_stage_and_awards_xp(uow, session_factory, monkeypatch):
    async def ok(*a, **k):
        return True

    monkeypatch.setattr(onb, "to_wav_16k", ok)
    await UserService(uow).register(USER_ID, "u", "U")
    state = _fsm()
    await state.set_state(onb.OnboardingFSM.demo_voice)

    msg = _message()
    await onb.ob_demo_check(msg, state, _stt(onb.DEMO_PHRASE), UserService(uow))

    assert await state.get_state() is None  # демо завершено
    assert await ob.get_stage(uow, USER_ID) == ob.STAGE_DEMO
    assert any("Услышал" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        assert (await UnitOfWork(session).users.get_by_telegram_id(USER_ID)).xp > 0


async def test_demo_check_bad_audio(uow, monkeypatch):
    async def bad(*a, **k):
        return False

    monkeypatch.setattr(onb, "to_wav_16k", bad)
    state = _fsm()
    await state.set_state(onb.OnboardingFSM.demo_voice)
    msg = _message()
    await onb.ob_demo_check(msg, state, _stt(), UserService(uow))
    assert any("Не удалось обработать" in c.args[0] for c in msg.answer.await_args_list)


async def test_demo_check_unrecognized(uow, monkeypatch):
    async def ok(*a, **k):
        return True

    monkeypatch.setattr(onb, "to_wav_16k", ok)
    state = _fsm()
    await state.set_state(onb.OnboardingFSM.demo_voice)
    msg = _message()
    await onb.ob_demo_check(msg, state, _stt(text=None), UserService(uow))
    assert any("Не расслышал" in c.args[0] for c in msg.answer.await_args_list)


def _callback(data: str, user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    cb.message.text = ""
    return cb


async def test_demo_translate_appends_russian():
    cb = _callback("ob:translate")
    cb.message.text = f"🎙 Твой первый челлендж!\n\n<b>{onb.DEMO_PHRASE}</b>"
    await onb.ob_demo_translate(cb)
    cb.message.edit_text.assert_awaited()
    assert "Перевод" in cb.message.edit_text.await_args.args[0]
    cb.answer.assert_awaited()


async def test_demo_translate_no_duplicate():
    cb = _callback("ob:translate")
    cb.message.text = f"<b>{onb.DEMO_PHRASE}</b>\n\n🇷🇺 Перевод: уже показан"
    await onb.ob_demo_translate(cb)
    cb.message.edit_text.assert_not_awaited()
    cb.answer.assert_awaited()
