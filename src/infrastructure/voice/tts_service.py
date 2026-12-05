"""TTS Service: стратегия с движками и параллельным race (first-wins)."""
import asyncio
import logging
import os
import re
import tempfile
import time
import hashlib
from abc import ABC, abstractmethod

from src.infrastructure.voice.utils import to_ogg_opus

logger = logging.getLogger(__name__)


class TTSEngine(ABC):
    name: str = "base"

    @abstractmethod
    async def is_available(self) -> bool: ...

    @abstractmethod
    async def synthesize(self, text: str, voice: str) -> str | None:
        """Возвращает путь к OGG-файлу или None."""


# ═══════════════════════════════════════════════
# Edge TTS (Microsoft, интернет — лучшее качество)
# ═══════════════════════════════════════════════
class EdgeTTSEngine(TTSEngine):
    """edge-tts — хорошее качество, но требует прямой доступ к Microsoft.
    Через Tor/SOCKS-прокси обычно не работает — будет таймаут.
    В параллельном race это не мешает: pyttsx3 победит раньше.
    """

    name = "edge"

    def __init__(self, timeout: float = 15.0, cooldown_seconds: float = 300.0):
        self._timeout = timeout
        self._import_ok: bool | None = None
        # Временный cooldown вместо вечного отключения: Microsoft может
        # блокировать датацентровые IP (VPS), но через 5 минут пробуем снова.
        self._cooldown_seconds = cooldown_seconds
        self._disabled_until: float = 0.0

    async def is_available(self) -> bool:
        if time.monotonic() < self._disabled_until:
            return False
        if self._import_ok is None:
            try:
                import edge_tts  # noqa: F401
                self._import_ok = True
                logger.info("TTS: edge-tts доступен")
            except ImportError:
                self._import_ok = False
                logger.warning("TTS: edge-tts не установлен")
        return self._import_ok

    async def synthesize(self, text: str, voice: str) -> str | None:
        import edge_tts

        mp3_fd, mp3_path = tempfile.mkstemp(suffix=".mp3")
        os.close(mp3_fd)
        ogg_fd, ogg_path = tempfile.mkstemp(suffix=".ogg")
        os.close(ogg_fd)
        success = False
        try:
            comm = edge_tts.Communicate(text, voice)
            await asyncio.wait_for(comm.save(mp3_path), timeout=self._timeout)
            if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) < 1000:
                return None
            ok = await to_ogg_opus(mp3_path, ogg_path)
            if ok and os.path.exists(ogg_path) and os.path.getsize(ogg_path) > 1000:
                logger.info("TTS edge: ok (%d байт)", os.path.getsize(ogg_path))
                success = True
                return ogg_path
            return None
        except Exception as exc:
            logger.warning("TTS edge error: %s (cooldown %.0fс)", exc, self._cooldown_seconds)
            self._disabled_until = time.monotonic() + self._cooldown_seconds
            return None
        finally:
            try:
                os.unlink(mp3_path)
            except OSError:
                pass
            # При неудаче удаляем и ogg — иначе пустой/битый файл течёт на диск.
            if not success:
                try:
                    os.unlink(ogg_path)
                except OSError:
                    pass


# ═══════════════════════════════════════════════
# RouterAI TTS (облачный fallback для VPS)
# ═══════════════════════════════════════════════
class RouterAITTSEngine(TTSEngine):
    """Озвучка через OpenAI-совместимый /audio/speech RouterAI.

    Работает с серверных IP, где edge-tts заблокирован Microsoft.
    Использует тот же ключ/базовый URL, что и чат (актуальные — из AIClient).
    """

    name = "routerai"

    def __init__(self, ai_client, model: str = "hexgrad/kokoro-82m", timeout: float = 30.0):
        self._ai = ai_client
        self._model = model
        self._timeout = timeout

    async def is_available(self) -> bool:
        provider = getattr(self._ai, "_routerai", None)
        return bool(provider and provider.configured)

    def _map_voice(self, voice: str) -> str:
        """Маппинг голосов под конкретную TTS-модель RouterAI."""
        if "kokoro" in self._model:
            # Kokoro: af_/am_ (US), bf_/bm_ (UK) и т.д. Английский женский по умолчанию.
            if voice.startswith(("af_", "am_", "bf_", "bm_", "ef_", "em_", "ff_", "hf_", "hm_", "if_", "im_", "jf_", "jm_", "pf_", "pm_", "zf_", "zm_")):
                return voice
            return "af_nova"
        # OpenAI-совместимые модели (tts-1 и т.п.)
        return voice if voice in {"alloy", "echo", "fable", "onyx", "nova", "shimmer"} else "nova"

    async def synthesize(self, text: str, voice: str) -> str | None:
        provider = self._ai._routerai
        client = provider._client_instance()
        if client is None:
            return None
        mp3_fd, mp3_path = tempfile.mkstemp(suffix=".mp3")
        os.close(mp3_fd)
        ogg_fd, ogg_path = tempfile.mkstemp(suffix=".ogg")
        os.close(ogg_fd)
        success = False
        try:
            api_voice = self._map_voice(voice)
            response = await asyncio.wait_for(
                client.audio.speech.create(
                    model=self._model,
                    voice=api_voice,
                    input=text,
                    response_format="mp3",
                ),
                timeout=self._timeout,
            )
            data = response.content if hasattr(response, "content") else bytes(response)
            with open(mp3_path, "wb") as f:
                f.write(data)
            if os.path.getsize(mp3_path) < 1000:
                return None
            ok = await to_ogg_opus(mp3_path, ogg_path)
            if ok and os.path.exists(ogg_path) and os.path.getsize(ogg_path) > 1000:
                logger.info("TTS routerai: ok (%d байт)", os.path.getsize(ogg_path))
                success = True
                return ogg_path
            return None
        except Exception as exc:
            logger.warning("TTS routerai error: %s", exc)
            return None
        finally:
            try:
                os.unlink(mp3_path)
            except OSError:
                pass
            if not success:
                try:
                    os.unlink(ogg_path)
                except OSError:
                    pass


# ═══════════════════════════════════════════════
# pyttsx3 (локальный, Windows SAPI)
# ═══════════════════════════════════════════════
class Pyttsx3Engine(TTSEngine):
    """pyttsx3 — локальный TTS через Windows SAPI. Работает без интернета."""

    name = "pyttsx3"

    def __init__(self):
        self._import_ok: bool | None = None

    async def is_available(self) -> bool:
        if self._import_ok is None:
            try:
                import pyttsx3  # noqa: F401
                self._import_ok = True
                logger.info("TTS: pyttsx3 доступен")
            except ImportError:
                self._import_ok = False
                logger.warning("TTS: pyttsx3 не установлен (pip install pyttsx3)")
        return self._import_ok

    async def synthesize(self, text: str, voice: str) -> str | None:
        wav_fd, wav_path = tempfile.mkstemp(suffix=".wav")
        os.close(wav_fd)
        ogg_fd, ogg_path = tempfile.mkstemp(suffix=".ogg")
        os.close(ogg_fd)
        success = False

        try:
            def _run() -> bool:
                import pyttsx3
                engine = pyttsx3.init()
                try:
                    voices = engine.getProperty("voices") or []
                    for v in voices:
                        vname = (v.name or "").lower()
                        vlang = ""
                        try:
                            if getattr(v, "languages", None):
                                lang0 = v.languages[0]
                                vlang = (
                                    lang0.decode(errors="ignore").lower()
                                    if isinstance(lang0, bytes)
                                    else str(lang0).lower()
                                )
                        except Exception:
                            pass
                        if (
                            "english" in vname
                            or "zira" in vname
                            or "david" in vname
                            or "en-us" in vlang
                            or "en_us" in vlang
                        ):
                            engine.setProperty("voice", v.id)
                            break
                except Exception:
                    pass
                engine.setProperty("rate", 150)
                engine.setProperty("volume", 0.95)
                engine.save_to_file(text, wav_path)
                engine.runAndWait()
                engine.stop()
                return os.path.exists(wav_path) and os.path.getsize(wav_path) > 1000

            ok = await asyncio.to_thread(_run)
            if not ok:
                return None

            ok = await to_ogg_opus(wav_path, ogg_path)
            if ok and os.path.exists(ogg_path) and os.path.getsize(ogg_path) > 1000:
                logger.info("TTS pyttsx3: ok (%d байт)", os.path.getsize(ogg_path))
                success = True
                return ogg_path
            return None
        except Exception as exc:
            logger.error("TTS pyttsx3 error: %s", exc)
            return None
        finally:
            try:
                os.unlink(wav_path)
            except OSError:
                pass
            # При неудаче удаляем и ogg — иначе пустой/битый файл течёт на диск.
            if not success:
                try:
                    os.unlink(ogg_path)
                except OSError:
                    pass


# ═══════════════════════════════════════════════
# Сервис: параллельный race движков
# ═══════════════════════════════════════════════
class TTSService:
    def __init__(self, engines: list[TTSEngine]):
        self._engines = engines
        self._cache: dict[str, bytes] = {}
        self._cache_limit = 64
        self._cache_lock = asyncio.Lock()

    async def _try_engine(
        self, engine: TTSEngine, text: str, voice: str
    ) -> tuple[TTSEngine, str | None]:
        try:
            result = await engine.synthesize(text, voice)
            return engine, result
        except Exception as exc:
            logger.debug("TTS %s crashed: %s", engine.name, exc)
            return engine, None

    async def synthesize(self, text: str, voice: str = "en-US-AvaMultilingualNeural") -> str | None:
        text=(text or "").strip()
        if not text: return None
        text=re.sub(r"<[^>]+>","",text).replace("**","").replace("__","")[:600]
        cache_key=hashlib.sha256(f"{voice}|{text}".encode()).hexdigest()
        async with self._cache_lock: cached=self._cache.get(cache_key)
        if cached:
            fd,path=tempfile.mkstemp(suffix=".ogg"); os.close(fd)
            with open(path,"wb") as f: f.write(cached)
            logger.info("TTS cache hit: %s",cache_key[:8]); return path
        available=[]
        for engine in self._engines:
            if await engine.is_available(): available.append(engine)
        for engine in sorted(available, key=lambda e: {"pyttsx3": 0, "edge": 1, "routerai": 2}.get(e.name, 3)):
            started=time.monotonic()
            _, result=await self._try_engine(engine,text,voice)
            logger.info("TTS %s: %.0fms",engine.name,(time.monotonic()-started)*1000)
            if result:
                try:
                    with open(result,"rb") as f: payload=f.read()
                finally:
                    try: os.unlink(result)
                    except OSError: pass
                async with self._cache_lock:
                    if len(self._cache)>=self._cache_limit: self._cache.pop(next(iter(self._cache)))
                    self._cache[cache_key]=payload
                fd,path=tempfile.mkstemp(suffix=".ogg"); os.close(fd)
                try:
                    with open(path,"wb") as f: f.write(payload)
                except OSError:
                    # Не оставляем пустой файл на диске при ошибке записи.
                    try: os.unlink(path)
                    except OSError: pass
                    raise
                return path
        return None

