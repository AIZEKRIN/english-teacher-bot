"""Тесты тренажёра произношения: старт, проверка голоса, XP, повтор/следующая.

STT/TTS/конвертация аудио — под моками; user_service реальный (для XP и mastery).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.pronunciation_service import PRONUNCIATION_PHRASES
from src.application.services.user_service import UserService
from src.application.unit_of_work import UnitOfWork
from src.presentation.handlers import pronunciation as pr

pytestmark = pytest.mark.asyncio

USER_ID = 100
PHRASE = "hello world"


def _message(user_id: int = USER_ID, voice: bool = False) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    msg.answer_voice = AsyncMock()
    msg.voice = SimpleNamespace(file_id="f") if voice else None
    msg.bot = MagicMock()
    msg.bot.get_file = AsyncMock(return_value=SimpleNamespace(file_path="p"))
    msg.bot.download_file = AsyncMock()
    return msg


def _callback(user_id: int = USER_ID) -> MagicMock:
    cb = MagicMock()
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.answer_voice = AsyncMock()
    cb.message.edit_text = AsyncMock()
    cb.message.text = ""
    return cb


def _fsm() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=USER_ID, user_id=USER_ID))


def _tts(path=None):
    tts = MagicMock()
    tts.synthesize = AsyncMock(return_value=path)
    return tts


def _assessment(level=None):
    svc = MagicMock()
    svc.get_profile = AsyncMock(return_value=SimpleNamespace(cefr_level=level) if level else None)
    return svc


def _stt(text="hello world", source="local"):
    svc = MagicMock()
    svc.transcribe = AsyncMock(return_value=(text, source))
    return svc


# ─── Старт ───

async def test_start_sends_phrase_and_sets_state():
    state = _fsm()
    msg = _message()
    await pr.pronunciation_start(msg, state, _tts(), _assessment())
    assert await state.get_state() == pr.PronunciationFSM.waiting_voice.state
    assert (await state.get_data())["phrase"] in PRONUNCIATION_PHRASES["A2"]


async def test_start_caps_level_at_b2():
    state = _fsm()
    await pr.pronunciation_start(_message(), state, _tts(), _assessment(level="C1"))
    assert (await state.get_data())["phrase"] in PRONUNCIATION_PHRASES["B2"]


async def test_start_sends_voice_reference(tmp_path):
    ogg = tmp_path / "ref.ogg"
    ogg.write_bytes(b"data")
    msg = _message()
    await pr.pronunciation_start(msg, _fsm(), _tts(path=str(ogg)), _assessment())
    msg.answer_voice.assert_awaited()
    assert not ogg.exists()  # эталон удалён после отправки


async def test_back_clears_state():
    state = _fsm()
    await state.set_state(pr.PronunciationFSM.waiting_voice)
    msg = _message()
    await pr.pronunciation_back(msg, state)
    assert await state.get_state() is None


# ─── Проверка голоса ───

async def test_check_without_phrase_restarts(uow):
    state = _fsm()
    await state.set_state(pr.PronunciationFSM.waiting_voice)
    msg = _message(voice=True)
    await pr.pronunciation_check(msg, state, _stt(), UserService(uow))
    assert any("Начни заново" in c.args[0] for c in msg.answer.await_args_list)


async def test_check_scores_and_awards_xp(uow, session_factory, monkeypatch):
    async def ok(*a, **k):
        return True

    monkeypatch.setattr(pr, "to_wav_16k", ok)
    await UserService(uow).register(USER_ID, "u", "U")
    state = _fsm()
    await state.set_state(pr.PronunciationFSM.waiting_voice)
    await state.update_data(phrase=PHRASE)
    msg = _message(voice=True)
    await pr.pronunciation_check(msg, state, _stt(PHRASE, "local"), UserService(uow))

    assert any("Оценка" in c.args[0] for c in msg.answer.await_args_list)
    async with session_factory() as session:
        assert (await UnitOfWork(session).users.get_by_telegram_id(USER_ID)).xp > 0


# ─── Следующая фраза / повтор / не-голос ───

async def test_next_sends_next_phrase():
    state = _fsm()
    cb = _callback()
    await pr.pronunciation_next(cb, state, _tts(), _assessment())
    assert await state.get_state() == pr.PronunciationFSM.waiting_voice.state
    cb.message.answer.assert_awaited()
    cb.answer.assert_awaited()


async def test_repeat_resends_reference(tmp_path):
    ogg = tmp_path / "ref.ogg"
    ogg.write_bytes(b"data")
    state = _fsm()
    await state.update_data(phrase=PHRASE)
    cb = _callback()
    await pr.pronunciation_repeat(cb, state, _tts(path=str(ogg)))
    cb.message.answer_voice.assert_awaited()
    assert not ogg.exists()


async def test_repeat_without_phrase_noop():
    cb = _callback()
    await pr.pronunciation_repeat(cb, _fsm(), _tts())
    cb.message.answer_voice.assert_not_awaited()


async def test_non_voice_prompts():
    msg = _message()
    await pr.pronunciation_non_voice(msg)
    assert "голосовое" in msg.answer.await_args.args[0]


async def test_check_unrecognized(uow, monkeypatch):
    async def ok(*a, **k):
        return True

    monkeypatch.setattr(pr, "to_wav_16k", ok)
    state = _fsm()
    await state.set_state(pr.PronunciationFSM.waiting_voice)
    await state.update_data(phrase=PHRASE)
    msg = _message(voice=True)
    await pr.pronunciation_check(msg, state, _stt(None, "local"), UserService(uow))
    assert any("Не расслышал" in c.args[0] for c in msg.answer.await_args_list)


async def test_check_bad_audio(uow, monkeypatch):
    async def bad(*a, **k):
        return False

    monkeypatch.setattr(pr, "to_wav_16k", bad)
    state = _fsm()
    await state.set_state(pr.PronunciationFSM.waiting_voice)
    await state.update_data(phrase=PHRASE)
    msg = _message(voice=True)
    await pr.pronunciation_check(msg, state, _stt(PHRASE), UserService(uow))
    assert any("Не удалось обработать" in c.args[0] for c in msg.answer.await_args_list)


# ─── Перевод эталона (🌐 Перевести) ───

TRANSLATED_PHRASE = "Thank you very much for your help."


async def test_translate_appends_russian():
    state = _fsm()
    await state.update_data(phrase=TRANSLATED_PHRASE)
    cb = _callback()
    cb.message.text = f"🎉 <b>Оценка: 7/10</b>\n\n📖 Эталон: {TRANSLATED_PHRASE}"
    await pr.pronunciation_translate(cb, state)
    cb.message.edit_text.assert_awaited()
    assert "Перевод" in cb.message.edit_text.await_args.args[0]
    assert "Большое спасибо" in cb.message.edit_text.await_args.args[0]
    cb.answer.assert_awaited()


async def test_translate_no_duplicate():
    state = _fsm()
    await state.update_data(phrase=TRANSLATED_PHRASE)
    cb = _callback()
    cb.message.text = f"📖 Эталон: {TRANSLATED_PHRASE}\n\n🇷🇺 Перевод: уже показан"
    await pr.pronunciation_translate(cb, state)
    cb.message.edit_text.assert_not_awaited()
    cb.answer.assert_awaited()


async def test_translate_unknown_phrase_alerts():
    state = _fsm()
    await state.update_data(phrase="totally unknown sentence xyz")
    cb = _callback()
    await pr.pronunciation_translate(cb, state)
    cb.message.edit_text.assert_not_awaited()
    assert cb.answer.await_args.kwargs.get("show_alert") is True


async def test_translate_without_phrase_alerts():
    cb = _callback()
    await pr.pronunciation_translate(cb, _fsm())
    cb.message.edit_text.assert_not_awaited()
    assert cb.answer.await_args.kwargs.get("show_alert") is True

# ─── Старт из кнопки (план дня/напоминание) ───

async def test_start_cb_from_callback():
    state = _fsm()
    cb = _callback()
    await pr.pronunciation_start_cb(cb, state, _tts(), _assessment())
    assert await state.get_state() == pr.PronunciationFSM.waiting_voice.state
    cb.message.answer.assert_awaited()
    cb.answer.assert_awaited()

