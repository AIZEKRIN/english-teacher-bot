"""Утилиты для конвертации аудио через FFmpeg."""
import asyncio
import logging
import shutil

logger = logging.getLogger(__name__)

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"


async def _run_ffmpeg(*args: str, timeout: int = 60) -> bool:
    """Запускает ffmpeg с аргументами. Возвращает True при успехе."""
    try:
        proc = await asyncio.create_subprocess_exec(
            FFMPEG, "-y", *args,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            logger.error("ffmpeg timeout")
            return False
        if proc.returncode != 0:
            logger.error("ffmpeg failed: %s", stderr.decode(errors="ignore")[:300])
            return False
        return True
    except FileNotFoundError:
        logger.error("ffmpeg not found in PATH — установи FFmpeg")
        return False


async def to_ogg_opus(src: str, dst: str) -> bool:
    """MP3/WAV → OGG Opus (для голосовых сообщений Telegram)."""
    return await _run_ffmpeg(
        "-i", src,
        "-c:a", "libopus", "-b:a", "32k", "-ar", "48000", "-ac", "1",
        "-f", "ogg", dst,
    )


async def to_wav_16k(src: str, dst: str) -> bool:
    """OGG/MP3 → WAV 16kHz mono (для Whisper)."""
    return await _run_ffmpeg(
        "-i", src,
        "-ar", "16000", "-ac", "1",
        "-c:a", "pcm_s16le", dst,
    )