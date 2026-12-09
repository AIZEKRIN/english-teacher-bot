"""Тесты голосовых путей AI-чата: распознавание речи (STT) и голосовой ответ (TTS)."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from src.presentation.handlers import ai_chat


def _message(user_id: int = 100, voice: bool = True) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.answer = AsyncMock()
    msg.answer_voice = AsyncMock()
    msg.voice = SimpleNamespace(file_id="f") if voice else None
    msg.bot = MagicMock()
    msg.bot.get_file = AsyncMock(return_value=SimpleNamespace(file_path="p"))
    msg.bot.download_file = AsyncMock()
    msg.bot.send_chat_action = AsyncMock()
    return msg


def _stt(text="hello", source="local") -> MagicMock:
    svc = MagicMock()
    svc.transcribe = AsyncMock(return_value=(text, source))
    return svc


async def test_transcribe_voice_without_voice_returns_none():
    assert await ai_chat._transcribe_voice(_message(voice=False), _stt()) is None


async def test_transcribe_voice_success(monkeypatch):
    async def ok(*a, **k):
        return True

    monkeypatch.setattr(ai_chat, "to_wav_16k", ok)
    assert await ai_chat._transcribe_voice(_message(), _stt("recognized text")) == "recognized text"


async def test_transcribe_voice_conversion_fails(monkeypatch):
    async def bad(*a, **k):
        return False

    monkeypatch.setattr(ai_chat, "to_wav_16k", bad)
    msg = _message()
    assert await ai_chat._transcribe_voice(msg, _stt()) is None
    assert any("Не удалось конвертировать" in c.args[0] for c in msg.answer.await_args_list)


async def test_transcribe_voice_unrecognized(monkeypatch):
    async def ok(*a, **k):
        return True

    monkeypatch.setattr(ai_chat, "to_wav_16k", ok)
    msg = _message()
    assert await ai_chat._transcribe_voice(msg, _stt(text=None)) is None
    assert any("Не удалось распознать" in c.args[0] for c in msg.answer.await_args_list)


async def test_send_voice_reply_without_audio_does_nothing():
    tts = MagicMock()
    tts.synthesize = AsyncMock(return_value=None)
    msg = _message()
    await ai_chat._send_voice_reply(msg, "hi", tts)
    msg.answer_voice.assert_not_awaited()


async def test_send_voice_reply_sends_and_charges_usage(tmp_path):
    ogg = tmp_path / "reply.ogg"
    ogg.write_bytes(b"x" * 100)
    tts = MagicMock()
    tts.synthesize = AsyncMock(return_value=str(ogg))
    ai = MagicMock()
    ai.record_tts = AsyncMock()

    msg = _message()
    await ai_chat._send_voice_reply(msg, "hello <b>world</b>", tts, ai)

    msg.answer_voice.assert_awaited()
    ai.record_tts.assert_awaited()  # списываем символы озвучки
