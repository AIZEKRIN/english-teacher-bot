# AI Router

The bot uses a single cloud AI provider: **RouterAI** (OpenAI-compatible aggregator,
hosted in Russia — no proxy required on VPS). Ollama, Gemini and OpenAI providers
were removed as unused on VPS (commit `75b6d49`). The application-level `AIClient`
API is preserved.

## Routing

- `AI_PRIMARY_PROVIDER=routerai` (the only provider).
- RouterAI connects directly, bypassing `TELEGRAM_PROXY`.
- Requests that fail transiently are retried by the aiogram `NetworkRetryMiddleware`.
- A billing/quota 429 response enters a cooldown (`AI_FALLBACK_COOLDOWN`) so users
  don't wait 30 seconds on every message.
- The AI admin panel (Telegram `/admin` → AI) can change the API key and the model
  at runtime — no bot restart required.

## Smart model selection

`OpenAICompatibleProvider` picks `ROUTERAI_MODEL` for normal requests and switches
to `ROUTERAI_SMART_MODEL` when `max_tokens >= 700` (deep lesson generation,
essays, long roleplays).

## Environment

```env
AI_ENABLED=true
AI_PRIMARY_PROVIDER=routerai
AI_PROVIDER_TIMEOUT=30
AI_FALLBACK_COOLDOWN=60

ROUTERAI_ENABLED=true
ROUTERAI_API_KEY=<your key from routerai.ru>
ROUTERAI_BASE_URL=https://routerai.ru/api/v1
ROUTERAI_MODEL=openai/gpt-4o-mini
ROUTERAI_SMART_MODEL=anthropic/claude-haiku-4.5
```

`ROUTERAI_API_KEY` is **required** — without it `AIClient` reports `configured=False`
and every AI feature (chat, essays, roleplay, lesson generation, pronunciation TTS)
returns an authentication error.

## Runtime overrides (admin panel)

Values saved to the `app_settings` table take priority over `.env`:

- `/admin` → «🤖 ИИ» → change key or model.
- On bot start, `AIManagementService.apply_db_overrides()` applies stored values
  to the live `AIClient`.
- `Reset to .env` clears both overrides.

## Billing / quota protection

A 429 response with `insufficient_quota` / `credit_balance_exhausted` enters a
long cooldown instead of blocking users on every message. The admin AI panel
shows the remaining cooldown and the block reason.

## Pricing

`AIPricingService` caches per-model RUB prices in `app_settings` (key
`ai_prices_json`). Prices can be refreshed from the public RouterAI catalog
(`https://routerai.ru/api/v1/models`) via the admin panel, or automatically
when the cache is older than 24 hours. The daily spend is tracked per user in
`ai_usage` and capped by `AI_DAILY_BUDGET_RUB` (0 = unlimited).
