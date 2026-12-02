# English Bot v1.0.7 — Stabilization release

## AI Router

- Ollama remains the local primary provider and bypasses the Telegram/Tor proxy.
- Optional Gemini and OpenAI providers remain available as fallbacks.
- Provider health, cooldowns, fallback routing and admin diagnostics are preserved.
- Default local model is `qwen3:8b`, a better fit for an 8 GB GPU than a 14B Q4 model. Existing installed models are not removed.

## Reliability

- Hardened streak handling for legacy users whose `last_activity` is missing.
- Same-day activity never increments the streak twice.
- AI quota is checked before a request and persisted only after a successful AI response, so provider failures do not consume the daily request quota.
- Daily AI usage lookup uses an indexed UTC day range instead of scanning the user's full history.
- Expired duels are recovered once immediately during bot startup and then checked hourly by APScheduler.
- Bot/health/database shutdown paths are cleaned up more explicitly.

## Testing / packaging

- Added `pytest` and `pytest-asyncio` to `requirements.txt`.
- Release archive excludes Python bytecode caches and runtime artifacts.
- Existing admin, adaptive learning, progress, vocabulary, assessment, duel, tournament, STT/TTS, Alembic and Docker functionality is preserved.
