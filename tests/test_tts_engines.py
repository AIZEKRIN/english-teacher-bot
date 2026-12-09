"""Тесты тел TTS-движков: Edge (mp3→ogg) и RouterAI (облачный fallback).

edge_tts.Communicate и ffmpeg-конвертация подменяются — сеть/ffmpeg не задействованы.
"""
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

from src.infrastructure.voice import tts_service
from src.infrastructure.voice.tts_service import EdgeTTSEngine, RouterAITTSEngine


async def _fake_to_ogg(src, dst) -> bool:
    with open(dst, "wb") as f:
        f.write(b"o" * 2000)
    return True


def _patch_edge(monkeypatch, *, mp3_size: int = 2000, error: Exception | None = None):
    import edge_tts

    class _Comm:
        def __init__(self, text, voice):
            self.text, self.voice = text, voice

        async def save(self, path):
            if error:
                raise error
            with open(path, "wb") as f:
                f.write(b"m" * mp3_size)

    monkeypatch.setattr(edge_tts, "Communicate", _Comm)
    monkeypatch.setattr(tts_service, "to_ogg_opus", _fake_to_ogg)


# ─── Edge ───

async def test_edge_synthesize_success(monkeypatch):
    _patch_edge(monkeypatch)
    out = await EdgeTTSEngine().synthesize("hello", "en-US-AvaMultilingualNeural")
    assert out and os.path.exists(out)
    os.unlink(out)


async def test_edge_synthesize_too_small_returns_none(monkeypatch):
    _patch_edge(monkeypatch, mp3_size=10)  # < 1000 байт → отказ
    assert await EdgeTTSEngine().synthesize("hi", "voice") is None


async def test_edge_synthesize_error_sets_cooldown(monkeypatch):
    _patch_edge(monkeypatch, error=RuntimeError("network"))
    engine = EdgeTTSEngine(cooldown_seconds=120)
    assert await engine.synthesize("hi", "voice") is None
    assert engine._disabled_until > 0  # включён cooldown


# ─── RouterAI ───

def _routerai_engine(*, content: bytes = b"a" * 2000) -> RouterAITTSEngine:
    response = SimpleNamespace(content=content)
    client = SimpleNamespace(
        audio=SimpleNamespace(speech=SimpleNamespace(create=AsyncMock(return_value=response)))
    )
    ai = SimpleNamespace(_routerai=SimpleNamespace(_client_instance=lambda: client))
    return RouterAITTSEngine(ai, model="hexgrad/kokoro-82m")


async def test_routerai_synthesize_without_client_returns_none():
    ai = SimpleNamespace(_routerai=SimpleNamespace(_client_instance=lambda: None))
    assert await RouterAITTSEngine(ai).synthesize("hi", "af_nova") is None


async def test_routerai_synthesize_success(monkeypatch):
    monkeypatch.setattr(tts_service, "to_ogg_opus", _fake_to_ogg)
    out = await _routerai_engine().synthesize("hello", "af_nova")
    assert out and os.path.exists(out)
    os.unlink(out)


async def test_routerai_synthesize_small_payload_returns_none(monkeypatch):
    monkeypatch.setattr(tts_service, "to_ogg_opus", _fake_to_ogg)
    assert await _routerai_engine(content=b"x").synthesize("hi", "af_nova") is None
