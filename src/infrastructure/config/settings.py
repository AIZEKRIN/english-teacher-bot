from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # AI — RouterAI: единственный провайдер (commit 75b6d49).
    # Другие AI-провайдеры не используются.
    # Хостинг в РФ — прокси не нужен и намеренно не наследуется от Telegram/Tor.
    routerai_enabled: bool = Field(default=True, alias="ROUTERAI_ENABLED")
    routerai_api_key: str | None = Field(default=None, alias="ROUTERAI_API_KEY")
    routerai_base_url: str = Field(default="https://routerai.ru/api/v1", alias="ROUTERAI_BASE_URL")
    routerai_model: str = Field(default="openai/gpt-4o-mini", alias="ROUTERAI_MODEL")
    routerai_smart_model: str = Field(default="anthropic/claude-haiku-4.5", alias="ROUTERAI_SMART_MODEL")
    routerai_tts_model: str = Field(default="hexgrad/kokoro-82m", alias="ROUTERAI_TTS_MODEL")
    ai_primary_provider: str = Field(default="routerai", alias="AI_PRIMARY_PROVIDER")
    ai_provider_timeout: float = Field(default=30.0, alias="AI_PROVIDER_TIMEOUT")
    ai_fallback_cooldown: int = Field(default=60, alias="AI_FALLBACK_COOLDOWN")
    telegram_proxy: str | None = Field(default=None, alias="TELEGRAM_PROXY")

    @field_validator("telegram_proxy", mode="before")
    @classmethod
    def empty_proxy_to_none(cls, v):
        """Пустая строка в .env означает «без прокси» (на VPS: TELEGRAM_PROXY="")."""
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip() if isinstance(v, str) else v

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

    # Premium (Telegram Stars). Цена по умолчанию; актуальная — в app_settings,
    # меняется из админки без перезапуска.
    premium_price_stars: int = Field(default=500, alias="PREMIUM_PRICE_STARS")
    premium_days: int = Field(default=30, alias="PREMIUM_DAYS")

    # Kill-switch расходов: дневной бюджет ИИ в рублях (0 = без лимита).
    ai_daily_budget_rub: float = Field(default=0.0, alias="AI_DAILY_BUDGET_RUB")

    # Час ежедневной рассылки «План дня» (МСК). Пользователь может изменить у себя.
    daily_plan_hour: int = Field(default=8, alias="DAILY_PLAN_HOUR")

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
    def is_routerai_configured(self) -> bool:
        return bool(self.routerai_api_key and self.routerai_base_url)
