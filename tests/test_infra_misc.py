"""Тесты инфраструктуры: логирование, health-сервер, bootstrap БД, db.init, ffmpeg-утилиты."""
import logging
import socket
from types import SimpleNamespace

import aiohttp

from src.infrastructure import health, logging_setup
from src.infrastructure.db import bootstrap


def test_setup_logging_no_duplicate_handlers():
    logging_setup.setup_logging()
    root = logging.getLogger()
    count = len(root.handlers)
    assert count >= 2  # консоль + файл
    logging_setup.setup_logging()  # повторный вызов не должен плодить хендлеры
    assert len(logging.getLogger().handlers) == count


async def test_health_server_serves_ok():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    runner = await health.start_health_server("127.0.0.1", port)
    try:
        async with (
            aiohttp.ClientSession() as client,
            client.get(f"http://127.0.0.1:{port}/health") as resp,
        ):
            data = await resp.json()
        assert data == {"status": "ok", "service": "english-teacher-bot"}
    finally:
        await runner.cleanup()


async def test_ensure_seed_content_seeds_once(engine):
    first = await bootstrap.ensure_seed_content(engine)
    assert first["lessons"] > 0
    assert first["tests"] > 0

    second = await bootstrap.ensure_seed_content(engine)
    assert second["lessons"] == first["lessons"]  # повторно не плодит дубли
    assert second["tests"] == first["tests"]


async def test_db_init_creates_schema(monkeypatch):
    from sqlalchemy.ext.asyncio import create_async_engine

    import src.infrastructure.db as db_pkg

    eng = create_async_engine("sqlite+aiosqlite:///:memory:")
    monkeypatch.setattr(db_pkg, "Settings", lambda: SimpleNamespace(database_url=":memory:"))
    monkeypatch.setattr(db_pkg, "create_async_engine", lambda url: eng)
    await db_pkg.init()  # не бросает, создаёт схему
    await eng.dispose()


# ─── FFmpeg-утилиты ───

def _fake_proc(returncode: int = 0, stderr: bytes = b"", hang: bool = False):
    proc = SimpleNamespace(returncode=returncode, kill=lambda: None)

    async def communicate():
        if hang:
            import asyncio
            await asyncio.sleep(10)
        return b"", stderr

    proc.communicate = communicate
    return proc


async def test_ffmpeg_success(monkeypatch):
    from src.infrastructure.voice import utils

    async def fake_exec(*args, **kwargs):
        return _fake_proc(returncode=0)

    monkeypatch.setattr(utils.asyncio, "create_subprocess_exec", fake_exec)
    assert await utils.to_wav_16k("in.ogg", "out.wav") is True
    assert await utils.to_ogg_opus("in.mp3", "out.ogg") is True


async def test_ffmpeg_nonzero_returncode(monkeypatch):
    from src.infrastructure.voice import utils

    async def fake_exec(*args, **kwargs):
        return _fake_proc(returncode=1, stderr=b"boom")

    monkeypatch.setattr(utils.asyncio, "create_subprocess_exec", fake_exec)
    assert await utils.to_wav_16k("in", "out") is False


async def test_ffmpeg_not_found(monkeypatch):
    from src.infrastructure.voice import utils

    async def fake_exec(*args, **kwargs):
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(utils.asyncio, "create_subprocess_exec", fake_exec)
    assert await utils.to_wav_16k("in", "out") is False


async def test_ffmpeg_timeout(monkeypatch):
    from src.infrastructure.voice import utils

    killed = {"n": 0}
    proc = _fake_proc(hang=True)
    proc.kill = lambda: killed.__setitem__("n", killed["n"] + 1)

    async def fake_exec(*args, **kwargs):
        return proc

    monkeypatch.setattr(utils.asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(utils, "FFMPEG", "ffmpeg")
    assert await utils._run_ffmpeg("-i", "x", timeout=0.01) is False
    assert killed["n"] == 1
