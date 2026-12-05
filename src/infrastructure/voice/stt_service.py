"""STT Service: faster-whisper (локально) → OpenAI Whisper API (fallback)."""
import asyncio
import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class STTEngine(ABC):
    name: str = "base"

    @abstractmethod
    async def is_available(self) -> bool: ...

    @abstractmethod
    async def transcribe(self, file_path: str) -> str | None: ...


class WhisperLocalEngine(STTEngine):
    """faster-whisper — локальная модель. Может не работать на Python 3.14."""

    name = "local"

    def __init__(self, model_size: str = "base", device: str = "cpu", compute_type: str = "int8", beam_size: int = 2, vad_filter: bool = True):
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        self._beam_size = max(1, beam_size)
        self._vad_filter = vad_filter
        self._model_lock = asyncio.Lock()
        self._model = None
        self._import_ok: bool | None = None

    async def is_available(self) -> bool:
        if self._import_ok is None:
            try:
                from faster_whisper import WhisperModel  # noqa: F401
                self._import_ok = True
                logger.info("STT: faster-whisper доступен")
            except ImportError as exc:
                self._import_ok = False
                logger.warning("STT: faster-whisper не установлен (%s)", exc)
        return self._import_ok

    async def _warm_model(self):
        if self._model is None:
            async with self._model_lock:
                if self._model is None:
                    await asyncio.to_thread(self._get_model)
        return self._model

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            logger.info("STT: загружаю модель '%s' (может занять ~30с)", self._model_size)
            self._model = WhisperModel(
                self._model_size, device=self._device, compute_type=self._compute_type
            )
        return self._model

    async def transcribe(self, file_path: str) -> str | None:
        try:
            def _run() -> str:
                model = self._get_model()
                segments, info = model.transcribe(
                    file_path,
                    beam_size=self._beam_size,
                    language=None,  # автоопределение языка: русский, английский, любой
                    condition_on_previous_text=False,
                    vad_filter=self._vad_filter,
                )
                text = " ".join(seg.text for seg in segments).strip()
                if text:
                    logger.info("STT local: язык=%s (p=%.2f)", getattr(info, "language", "?"), getattr(info, "language_probability", 0.0))
                return text

            return await asyncio.to_thread(_run)
        except Exception as exc:
            logger.error("STT local error: %s", exc)
            return None


class WhisperOpenAIEngine(STTEngine):
    """OpenAI Whisper API — облачный fallback."""

    name = "openai"

    def __init__(self, api_key: str | None):
        self._api_key = api_key
        self._client = None

    async def is_available(self) -> bool:
        return bool(self._api_key)

    def _get_client(self):
        if self._client is None:
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(api_key=self._api_key)
        return self._client

    async def transcribe(self, file_path: str) -> str | None:
        try:
            client = self._get_client()
            with open(file_path, "rb") as f:
                resp = await client.audio.transcriptions.create(
                    model="whisper-1", file=f,
                )
            return (resp.text or "").strip()
        except Exception as exc:
            logger.error("STT OpenAI error: %s", exc)
            return None


class STTService:
    def __init__(self, engines: list[STTEngine]):
        self._engines = engines

    async def transcribe(self, file_path: str) -> tuple[str | None, str]:
        """Возвращает (текст, имя_движка). (None, 'none') при провале."""
        for engine in self._engines:
            if not await engine.is_available():
                continue
            try:
                text = await engine.transcribe(file_path)
                if text:
                    return text, engine.name
            except Exception as exc:
                logger.error("STT %s error: %s", engine.name, exc)
        return None, "none"