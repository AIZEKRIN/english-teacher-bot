from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Bot
    bot_token: str = Field(..., description="Telegram bot token")
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")

    # Database
    database_url: str = Field(
        default="sqlite+aiosqlite:///./english_bot.db",
        alias="DATABASE_URL",
    )

    # Rate limit
    rate_limit_per_minute: int = Field(default=30, alias="RATE_LIMIT_PER_MINUTE")

    # AI
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_proxy: str | None = Field(default=None, alias="OPENAI_PROXY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")
    openai_enabled: bool = Field(default=True, alias="OPENAI_ENABLED")
    # RouterAI: РѕР±Р»Р°С‡РЅС‹Р№ OpenAI-СЃРѕРІРјРµСЃС‚РёРјС‹Р№ Р°РіСЂРµРіР°С‚РѕСЂ (РїСЂРёРѕСЂРёС‚РµС‚РЅС‹Р№ РїСЂРѕРІР°Р№РґРµСЂ).
    # РҐРѕСЃС‚РёРЅРі РІ Р Р¤ вЂ” РїСЂРѕРєСЃРё РЅРµ РЅСѓР¶РµРЅ Рё РЅР°РјРµСЂРµРЅРЅРѕ РЅРµ РЅР°СЃР»РµРґСѓРµС‚СЃСЏ РѕС‚ Telegram/Tor.
    routerai_enabled: bool = Field(default=True, alias="ROUTERAI_ENABLED")
    routerai_api_key: str | None = Field(default=None, alias="ROUTERAI_API_KEY")
    routerai_base_url: str = Field(default="https://routerai.ru/api/v1", alias="ROUTERAI_BASE_URL")
    routerai_model: str = Field(default="openai/gpt-4o-mini", alias="ROUTERAI_MODEL")
    routerai_smart_model: str = Field(default="anthropic/claude-haiku-4.5", alias="ROUTERAI_SMART_MODEL")
    routerai_tts_model: str = Field(default="hexgrad/kokoro-82m", alias="ROUTERAI_TTS_MODEL")
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")
    gemini_base_url: str = Field(default="https://generativelanguage.googleapis.com/v1beta/openai/", alias="GEMINI_BASE_URL")
    gemini_proxy: str | None = Field(default=None, alias="GEMINI_PROXY")
    gemini_enabled: bool = Field(default=True, alias="GEMINI_ENABLED")
    ollama_enabled: bool = Field(default=True, alias="OLLAMA_ENABLED")
    ai_provider: str = Field(default="auto", alias="AI_PROVIDER")
    ai_primary_provider: str = Field(default="routerai", alias="AI_PRIMARY_PROVIDER")
    ai_fallback_enabled: bool = Field(default=True, alias="AI_FALLBACK_ENABLED")
    ai_provider_timeout: float = Field(default=30.0, alias="AI_PROVIDER_TIMEOUT")
    ollama_timeout: float = Field(default=8.0, alias="OLLAMA_TIMEOUT")
    ai_health_ttl: int = Field(default=60, alias="AI_HEALTH_TTL")
    ai_fallback_cooldown: int = Field(default=60, alias="AI_FALLBACK_COOLDOWN")
    telegram_proxy: str | None = Field(default=None, alias="TELEGRAM_PROXY")

    @field_validator("telegram_proxy", mode="before")
    @classmethod
    def empty_proxy_to_none(cls, v):
        """РџСѓСЃС‚Р°СЏ СЃС‚СЂРѕРєР° РІ .env РѕР·РЅР°С‡Р°РµС‚ 'Р±РµР· РїСЂРѕРєСЃРё'."""
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip() if isinstance(v, str) else v
    ollama_host: str = Field(default="http://localhost:11434", alias="OLLAMA_HOST")
    ollama_model: str = Field(default="qwen3:8b", alias="OLLAMA_MODEL")
    # Model routing: fast for normal chats, smart for deep explanations
    ollama_fast_model: str = Field(default="qwen3:8b", alias="OLLAMA_FAST_MODEL")
    ollama_smart_model: str = Field(default="qwen3:14b", alias="OLLAMA_SMART_MODEL")
    ai_fast_mode: bool = Field(default=True, alias="AI_FAST_MODE")

    # Voice
    tts_enabled: bool = Field(default=True, alias="TTS_ENABLED")
    tts_voice: str = Field(default="en-US-AvaMultilingualNeural", alias="TTS_VOICE")
    tts_edge_enabled: bool = Field(default=True, alias="TTS_EDGE_ENABLED")
    stt_enabled: bool = Field(default=True, alias="STT_ENABLED")
    whisper_model: str = Field(default="base", alias="WHISPER_MODEL")
    whisper_device: str = Field(default="cpu", alias="WHISPER_DEVICE")
    whisper_compute_type: str = Field(default="int8", alias="WHISPER_COMPUTE_TYPE")
    whisper_beam_size: int = Field(default=2, alias="WHISPER_BEAM_SIZE")
    whisper_vad_filter: bool = Field(default=True, alias="WHISPER_VAD_FILTER")

    # AI quotas
    ai_free_daily_requests: int = Field(default=20, alias="AI_FREE_DAILY_REQUESTS")
    ai_premium_daily_requests: int = Field(default=500, alias="AI_PREMIUM_DAILY_REQUESTS")
    ai_enabled: bool = Field(default=True, alias="AI_ENABLED")

    # Premium (Telegram Stars). Р¦РµРЅР° РїРѕ СѓРјРѕР»С‡Р°РЅРёСЋ; Р°РєС‚СѓР°Р»СЊРЅР°СЏ вЂ” РІ app_settings,
    # РјРµРЅСЏРµС‚СЃСЏ РёР· Р°РґРјРёРЅРєРё Р±РµР· РїРµСЂРµР·Р°РїСѓСЃРєР°.
    premium_price_stars: int = Field(default=500, alias="PREMIUM_PRICE_STARS")
    premium_days: int = Field(default=30, alias="PREMIUM_DAYS")

    # Kill-switch расходов: дневной бюджет ИИ в рублях (0 = без лимита).
    ai_daily_budget_rub: float = Field(default=0.0, alias="AI_DAILY_BUDGET_RUB")

    # Production
    health_host: str = Field(default="0.0.0.0", alias="HEALTH_HOST")
    health_port: int = Field(default=8080, alias="HEALTH_PORT")
    use_alembic: bool = Field(default=False, alias="USE_ALEMBIC")

    @property
    def admin_ids(self) -> list[int]:
        if not self.admin_ids_raw:
            return []
        return [int(x.strip()) for x in self.admin_ids_raw.split(",") if x.strip()]

    @field_validator("bot_token")
    @classmethod
    def check_bot_token(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("bot_token must not be empty")
        return v

    @property
    def is_openai_configured(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def is_routerai_configured(self) -> bool:
        return bool(self.routerai_api_key and self.routerai_base_url)

    @property
    def effective_openai_proxy(self) -> str | None:
        """РСЃРїРѕР»СЊР·РѕРІР°С‚СЊ РѕС‚РґРµР»СЊРЅС‹Р№ proxy РґР»СЏ OpenAI; РµСЃР»Рё РЅРµ Р·Р°РґР°РЅ вЂ” proxy Telegram."""
        return self.openai_proxy or self.telegram_proxy

    @property
    def effective_gemini_proxy(self) -> str | None:
        """Gemini proxy is opt-in; fall back to the same cloud proxy as OpenAI."""
        return self.gemini_proxy or self.openai_proxy or self.telegram_proxy

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

