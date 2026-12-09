"""Тесты голосовых сервисов: STT (выбор движка) и TTS (кэш, порядок движков).

Движки подменяются фейками — сеть/ffmpeg не задействованы.
"""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.infrastructure.voice.stt_service import (
    STTService,
    WhisperLocalEngine,
)
from src.infrastructure.voice.tts_service import (
    RouterAITTSEngine,
    TTSService,
)

# ─── STT: выбор движка ───

class _FakeSTT:
    def __init__(self, name="fake", available=True, text="hello", error=None):
        self.name = name
        self._available = available
        self._text = text
        self._error = error

    async def is_available(self):
        return self._available

    async def transcribe(self, file_path):
        if self._error:
            raise self._error
        return self._text


async def test_stt_service_returns_first_success():
    svc = STTService([_FakeSTT("a", text=None, available=True), _FakeSTT("b", text="world")])
    text, source = await svc.transcribe("f")
    assert text == "world" and source == "b"


async def test_stt_service_all_fail_returns_none():
    svc = STTService([_FakeSTT("a", available=False), _FakeSTT("b", text=None)])
    assert await svc.transcribe("f") == (None, "none")


async def test_stt_service_skips_crashed_engine():
    svc = STTService([_FakeSTT("a", error=RuntimeError("boom")), _FakeSTT("b", text="ok")])
    text, source = await svc.transcribe("f")
    assert text == "ok" and source == "b"


async def test_whisper_local_transcribe_uses_model():
    class _Segment:
        text = "hello"

    class _Model:
        def transcribe(self, path, **kwargs):
            return [_Segment()], SimpleNamespace(language="en", language_probability=0.9)

    engine = WhisperLocalEngine()
    engine._model = _Model()
    assert await engine.transcribe("f.wav") == "hello"


async def test_whisper_local_transcribe_error_returns_none():
    class _Model:
        def transcribe(self, path, **kwargs):
            raise RuntimeError("fail")

    engine = WhisperLocalEngine()
    engine._model = _Model()
    assert await engine.transcribe("f.wav") is None


# ─── TTS: сервис, кэш, порядок ───

class _FakeTTS:
    def __init__(self, name="pyttsx3", available=True, path=None, error=None):
        self.name = name
        self._available = available
        self._path = path
        self._error = error
        self.calls = 0

    async def is_available(self):
        return self._available

    async def synthesize(self, text, voice):
        self.calls += 1
        if self._error:
            raise self._error
        return self._path


async def test_tts_service_empty_text_returns_none():
    assert await TTSService([_FakeTTS()]).synthesize("   ") is None


async def test_tts_service_success_and_cache(tmp_path):
    ref = tmp_path / "ref.ogg"
    ref.write_bytes(b"x" * 2000)
    engine = _FakeTTS(name="pyttsx3", path=str(ref))
    svc = TTSService([engine])

    first = await svc.synthesize("hello")
    assert first and os.path.exists(first)
    second = await svc.synthesize("hello")  # из кэша
    assert engine.calls == 1

    os.unlink(first)
    os.unlink(second)


async def test_tts_service_all_fail_returns_none():
    assert await TTSService([_FakeTTS(path=None)]).synthesize("hi") is None


async def test_tts_service_crashed_engine_returns_none():
    assert await TTSService([_FakeTTS(error=RuntimeError("boom"))]).synthesize("hi") is None


async def test_tts_service_prefers_local_engine():
    order = []

    class _Eng(_FakeTTS):
        async def synthesize(self, text, voice):
            order.append(self.name)
            return None

    svc = TTSService([_Eng("routerai"), _Eng("pyttsx3"), _Eng("edge")])
    await svc.synthesize("hi")
    assert order == ["pyttsx3", "edge", "routerai"]  # локальный первым


# ─── RouterAI TTS: маппинг голосов ───

def test_routerai_map_voice_kokoro():
    eng = RouterAITTSEngine(ai_client=MagicMock(), model="hexgrad/kokoro-82m")
    assert eng._map_voice("af_nova") == "af_nova"  # валидный kokoro-голос
    assert eng._map_voice("weird") == "af_nova"    # дефолт для kokoro


def test_routerai_map_voice_openai_style():
    eng = RouterAITTSEngine(ai_client=MagicMock(), model="openai/tts-1")
    assert eng._map_voice("alloy") == "alloy"
    assert eng._map_voice("weird") == "nova"


async def test_routerai_is_available_follows_configured():
    ai = MagicMock()
    ai._routerai = SimpleNamespace(configured=True)
    assert await RouterAITTSEngine(ai).is_available() is True
    ai._routerai = SimpleNamespace(configured=False)
    assert await RouterAITTSEngine(ai).is_available() is False
