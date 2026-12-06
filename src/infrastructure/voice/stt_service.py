"""STT Service: faster-whisper (Р»РѕРєР°Р»СЊРЅРѕ) в†’ OpenAI Whisper API (fallback)."""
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
    """faster-whisper вЂ” Р»РѕРєР°Р»СЊРЅР°СЏ РјРѕРґРµР»СЊ. РњРѕР¶РµС‚ РЅРµ СЂР°Р±РѕС‚Р°С‚СЊ РЅР° Python 3.14."""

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
                logger.info("STT: faster-whisper РґРѕСЃС‚СѓРїРµРЅ")
            except ImportError as exc:
                self._import_ok = False
                logger.warning("STT: faster-whisper РЅРµ СѓСЃС‚Р°РЅРѕРІР»РµРЅ (%s)", exc)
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
            logger.info("STT: Р·Р°РіСЂСѓР¶Р°СЋ РјРѕРґРµР»СЊ '%s' (РјРѕР¶РµС‚ Р·Р°РЅСЏС‚СЊ ~30СЃ)", self._model_size)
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
                    language=None,  # Р°РІС‚РѕРѕРїСЂРµРґРµР»РµРЅРёРµ СЏР·С‹РєР°: СЂСѓСЃСЃРєРёР№, Р°РЅРіР»РёР№СЃРєРёР№, Р»СЋР±РѕР№
                    condition_on_previous_text=False,
                    vad_filter=self._vad_filter,
                )
                text = " ".join(seg.text for seg in segments).strip()
                if text:
                    logger.info("STT local: СЏР·С‹Рє=%s (p=%.2f)", getattr(info, "language", "?"), getattr(info, "language_probability", 0.0))
                return text

            return await asyncio.to_thread(_run)
        except Exception as exc:
            logger.error("STT local error: %s", exc)
            return None


class STTService:
    def __init__(self, engines: list[STTEngine]):
        self._engines = engines

    async def transcribe(self, file_path: str) -> tuple[str | None, str]:
        """Р’РѕР·РІСЂР°С‰Р°РµС‚ (С‚РµРєСЃС‚, РёРјСЏ_РґРІРёР¶РєР°). (None, 'none') РїСЂРё РїСЂРѕРІР°Р»Рµ."""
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