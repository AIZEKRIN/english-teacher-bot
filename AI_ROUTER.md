# AI Router

The bot uses a health-aware provider router without changing the application-level `AIClient` API.

## Routing

- `AI_PROVIDER=auto` uses `AI_PRIMARY_PROVIDER` (default: `ollama`).
- Ollama is local and bypasses proxy environment settings.
- Gemini uses Google's official OpenAI-compatible endpoint when `GEMINI_API_KEY` is configured.
- OpenAI remains a cloud fallback.
- Provider failures enter a cooldown to avoid hammering unavailable services.
- 4xx authentication/permission/region-style failures are not retried against the same provider during the request.

## Environment

```env
AI_ENABLED=true
AI_PROVIDER=auto
AI_PRIMARY_PROVIDER=ollama
AI_FALLBACK_ENABLED=true
AI_PROVIDER_TIMEOUT=30
AI_FALLBACK_COOLDOWN=300

OLLAMA_ENABLED=true
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen2.5:14b

GEMINI_ENABLED=true
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.8-flash
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
GEMINI_PROXY=

OPENAI_ENABLED=true
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
OPENAI_PROXY=
```

`GEMINI_PROXY`, `OPENAI_PROXY` and then `TELEGRAM_PROXY` are considered for cloud routing. Ollama deliberately does not inherit those proxies.

Provider counters shown in the admin panel are process-local since the current bot start. The persisted daily AI quota/usage remains in SQLite/Postgres and is still the source of truth for user limits.


## Local model routing

Short interactions use `OLLAMA_FAST_MODEL` (default `qwen3:8b`). Deeper generations requesting
700 or more output tokens use `OLLAMA_SMART_MODEL` (default `qwen3:14b`). Ollama health checks
require both configured models to be present locally.

## Billing/quota protection

A cloud provider returning a billing/quota 429 enters a 24-hour cooldown instead of being called
again on every Telegram message. The admin AI panel shows the cooldown and block reason.
