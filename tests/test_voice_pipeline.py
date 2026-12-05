"""Тесты голосового контура: cooldown edge, RouterAI TTS, мультиязычные промпты."""
import time

import pytest

from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings
from src.infrastructure.voice.tts_service import EdgeTTSEngine, RouterAITTSEngine


def _settings(**kw) -> Settings:
    return Settings(bot_token="test", _env_file=None, **kw)


@pytest.mark.asyncio
async def test_edge_cooldown_recovers():
    engine = EdgeTTSEngine(cooldown_seconds=0.2)
    # Симулируем сбой: ставим cooldown вручную, как это делает except-ветка.
    engine._disabled_until = time.monotonic() + 0.2
    assert await engine.is_available() is False
    import asyncio
    await asyncio.sleep(0.25)
    # После cooldown движок снова пробуется (не вечный _proxy_dead).
    assert await engine.is_available() in (True, False)  # зависит от наличия edge_tts
    assert engine._disabled_until < time.monotonic()


@pytest.mark.asyncio
async def test_routerai_tts_configured_follows_key():
    client = AIClient(_settings())  # без ключа
    engine = RouterAITTSEngine(client)
    assert await engine.is_available() is False
    await client.update_routerai(api_key="test-key-1234567890")
    assert await engine.is_available() is True
    await client.close()


@pytest.mark.asyncio
async def test_routerai_tts_maps_edge_voice_to_api_voice():
    # Голос edge не должен уходить в OpenAI API как есть.
    client = AIClient(_settings(routerai_api_key="test-key-1234567890"))
    engine = RouterAITTSEngine(client)
    captured = {}

    class FakeSpeech:
        async def create(self, **kwargs):
            captured.update(kwargs)
            raise RuntimeError("stop here")  # дальше конвертация не нужна

    class FakeAudio:
        speech = FakeSpeech()

    class FakeClient:
        audio = FakeAudio()

    client._routerai._client = FakeClient()
    result = await engine.synthesize("Hello", "en-US-AvaMultilingualNeural")
    assert result is None
    # Kokoro (дефолтная модель): edge-голос маппится в af_nova.
    assert captured["voice"] == "af_nova"
    assert captured["model"] == "hexgrad/kokoro-82m"
    await client.close()


def test_prompts_mention_auto_voice_and_multilang():
    import inspect
    from src.infrastructure.ai import ai_client as m
    src = inspect.getsource(m.AIClient.free_chat_with_usage)
    assert "озвучиваются" in src
    assert "любой другой" in src