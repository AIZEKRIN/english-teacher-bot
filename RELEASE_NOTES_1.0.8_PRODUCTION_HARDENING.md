# English Teacher Bot 1.0.8 Production Hardening

## AI Router v2 fixes
- OpenAI quota exhaustion (429 insufficient_quota / credit_balance_exhausted) no longer blocks Telegram users with repeated 30s waits.
- Provider is temporarily disabled after permanent billing errors.
- Ollama remains primary local fallback.
- Provider status remains visible in admin monitoring.

## Verification
- Existing project test suite preserved.
- No architecture changes: aiogram 3, SQLAlchemy async, existing routers/services kept.
