"""Тесты AI-чата: свободный чат, ролевая игра, проверка эссе, таймаут/ошибки ИИ.

Хендлеры вызываем напрямую с фейковым AIService/UserService и FSMContext.
Голосовые пути (STT/TTS) мокаются.
"""
from unittest.mock import AsyncMock, MagicMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.presentation.handlers import ai_chat

USER_ID = 100


class FakeAIService:
    def __init__(self, reply="reply text"):
        self.reply = reply
        self.chat_calls = 0
        self.recorded = 0

    async def chat(self, message, history=None, learner_context=None, user_id=None, usage=None):
        self.chat_calls += 1
        if usage is not None:
            usage["input_tokens"] = 1
        return self.reply

    async def roleplay(self, scene, user_message, history=None, learner_context=None, user_id=None, usage=None):
        return self.reply

    async def check_essay(self, text, learner_context=None, user_id=None, usage=None):
        return self.reply

    async def record_success(self, *args, **kwargs):
        self.recorded += 1

    async def record_tts(self, user_id, chars):
        pass

    async def quota_status(self, user_id):
        return {"used": 0, "limit": 20, "remaining": 20}


def _user_service() -> MagicMock:
    us = MagicMock()
    us.get_learning_context = AsyncMock(return_value="ctx")
    return us


def _message(text: str = "hi", user_id: int = USER_ID, voice=None) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.chat = MagicMock(id=user_id)
    msg.text = text
    msg.voice = voice
    msg.answer = AsyncMock()
    msg.answer_voice = AsyncMock()
    msg.bot = MagicMock()
    msg.bot.send_chat_action = AsyncMock()
    return msg


def _fsm() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=USER_ID, user_id=USER_ID))


# ─── Чистые функции ───

def test_clean_markdown_strips_markup_and_escapes():
    cleaned = ai_chat._clean_markdown("**bold** <b>x</b> ## h")
    assert "**" not in cleaned and "##" not in cleaned
    assert "&lt;b&gt;" in cleaned


# ─── Меню ───

async def test_ai_main_shows_menu():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.free_chat)
    msg = _message()
    await ai_chat.ai_main(msg, state, FakeAIService())
    assert await state.get_state() is None
    assert "AI-чат" in msg.answer.await_args.args[0]


async def test_free_chat_start_sets_state():
    state = _fsm()
    await ai_chat.free_chat_start(_message(), state)
    assert await state.get_state() == ai_chat.AIChatFSM.free_chat.state
    assert (await state.get_data())["history"] == []


# ─── Свободный чат ───

async def test_free_chat_handler_replies_and_updates_history():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.free_chat)
    await state.update_data(history=[])
    ai = FakeAIService("Hi there")
    msg = _message(text="hello")
    await ai_chat.free_chat_handler(msg, state, ai, _user_service())

    assert any("AI:" in c.args[0] for c in msg.answer.await_args_list)
    history = (await state.get_data())["history"]
    assert history[-1] == {"role": "assistant", "content": "Hi there"}
    assert ai.recorded == 1  # квота списана после отправки


async def test_free_chat_handler_too_long_warns():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.free_chat)
    ai = FakeAIService()
    msg = _message(text="x" * (ai_chat.MAX_CHAT_INPUT + 1))
    await ai_chat.free_chat_handler(msg, state, ai, _user_service())
    assert "Слишком длинное" in msg.answer.await_args.args[0]
    assert ai.chat_calls == 0  # ИИ не вызывался


async def test_free_chat_back_returns_to_menu():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.free_chat)
    msg = _message()
    await ai_chat.free_chat_back(msg, state, FakeAIService())
    assert await state.get_state() is None
    assert "AI-чат" in msg.answer.await_args.args[0]


# ─── Ролевая игра ───

async def test_roleplay_scene_sets_state():
    state = _fsm()
    await ai_chat.roleplay_scene(_message(text="☕ Заказ в кафе"), state)
    assert await state.get_state() == ai_chat.AIChatFSM.roleplay.state
    assert (await state.get_data())["scene"] == "☕ Заказ в кафе"


async def test_roleplay_handler_replies():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.roleplay)
    await state.update_data(scene="☕ Заказ в кафе", history=[])
    msg = _message(text="I'd like a coffee")
    await ai_chat.roleplay_handler(msg, state, FakeAIService("Persona reply"), _user_service())
    assert any("Персонаж" in c.args[0] for c in msg.answer.await_args_list)
    assert (await state.get_data())["history"][-1]["content"] == "Persona reply"


# ─── Проверка эссе ───

async def test_essay_start_sets_state():
    state = _fsm()
    await ai_chat.essay_start(_message(), state)
    assert await state.get_state() == ai_chat.AIChatFSM.essay_check.state


async def test_essay_handler_short_warns():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.essay_check)
    msg = _message(text="short")
    await ai_chat.essay_handler(msg, state, FakeAIService(), _user_service())
    assert "слишком короткий" in msg.answer.await_args.args[0]


async def test_essay_handler_too_long_warns():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.essay_check)
    msg = _message(text="x" * (ai_chat.MAX_ESSAY_INPUT + 1))
    await ai_chat.essay_handler(msg, state, FakeAIService(), _user_service())
    assert "слишком длинное" in msg.answer.await_args.args[0]


async def test_essay_handler_ok():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.essay_check)
    ai = FakeAIService("good essay")
    msg = _message(text="a" * 50)
    await ai_chat.essay_handler(msg, state, ai, _user_service())
    assert any("Результат проверки" in c.args[0] for c in msg.answer.await_args_list)
    assert await state.get_state() is None  # завершено → сброс
    assert ai.recorded == 1


async def test_essay_voice_prompts_text():
    msg = _message()
    await ai_chat.essay_voice(msg)
    assert "нужен текст" in msg.answer.await_args.args[0]


# ─── Назад ───

async def test_back_handler_without_state_shows_main_menu():
    msg = _message()
    await ai_chat.back_handler(msg, _fsm(), FakeAIService())
    assert "Главное меню" in msg.answer.await_args.args[0]


async def test_back_handler_with_state_returns_to_ai_menu():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.free_chat)
    msg = _message()
    await ai_chat.back_handler(msg, state, FakeAIService())
    assert await state.get_state() is None
    assert "AI-чат" in msg.answer.await_args.args[0]


# ─── Кнопки под ответом: 🔊 / 🔁 / 📥 ───

def _callback(data: str = "ai:tts") -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=USER_ID)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.chat = MagicMock(id=USER_ID)
    cb.message.answer = AsyncMock()
    cb.message.answer_voice = AsyncMock()
    cb.message.bot = MagicMock()
    cb.message.bot.send_chat_action = AsyncMock()
    return cb


async def test_ai_save_prompts_format():
    state = _fsm()
    cb = _callback("ai:save")
    await ai_chat.ai_save(cb, state)
    assert await state.get_state() == ai_chat.AIChatFSM.save_word.state
    cb.message.answer.assert_awaited()


async def test_ai_save_word_parses_and_saves():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.save_word)
    vocab = MagicMock()
    vocab.add_word = AsyncMock()
    us = _user_service()
    us.award_xp = AsyncMock()
    msg = _message(text="cat — кот")
    await ai_chat.ai_save_word(msg, state, vocab, us)
    vocab.add_word.assert_awaited()
    assert vocab.add_word.await_args.args[1] == "cat"
    assert vocab.add_word.await_args.args[2] == "кот"
    assert await state.get_state() is None


async def test_ai_save_word_bad_format_warns():
    state = _fsm()
    await state.set_state(ai_chat.AIChatFSM.save_word)
    vocab = MagicMock()
    vocab.add_word = AsyncMock()
    msg = _message(text="justoneword")
    await ai_chat.ai_save_word(msg, state, vocab, _user_service())
    vocab.add_word.assert_not_awaited()
    assert "формат" in msg.answer.await_args.args[0]


async def test_ai_tts_requires_last_answer():
    state = _fsm()
    cb = _callback("ai:tts")
    await ai_chat.ai_tts(cb, state, MagicMock(), FakeAIService())
    assert cb.answer.await_args.kwargs.get("show_alert") is True


# ─── _call_ai / _record_usage ───

async def test_call_ai_timeout(monkeypatch):
    async def fake_wait_for(coro, timeout):
        coro.close()
        raise TimeoutError

    monkeypatch.setattr(ai_chat.asyncio, "wait_for", fake_wait_for)
    msg = _message()

    async def coro():
        return "x"

    assert await ai_chat._call_ai(coro(), msg) is None
    assert "думает слишком долго" in msg.answer.await_args.args[0]


async def test_call_ai_error():
    msg = _message()

    async def coro():
        raise RuntimeError("boom")

    assert await ai_chat._call_ai(coro(), msg) is None
    assert "Ошибка ИИ" in msg.answer.await_args.args[0]


async def test_record_usage_swallows_errors():
    ai = MagicMock()
    ai.record_success = AsyncMock(side_effect=RuntimeError("db down"))
    await ai_chat._record_usage(ai, USER_ID, {"input_tokens": 1})  # не бросает
    ai.record_success.assert_awaited()
