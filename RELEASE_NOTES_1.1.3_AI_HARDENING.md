# Release 1.1.3 — AI Router + Admin Hardening

> ⚠️ **SUPERSEDED** by commit `75b6d49` ("remove unused Ollama/Gemini/OpenAI providers").
> RouterAI is now the **only** AI provider. See `AI_ROUTER.md` for the current setup.

Original scope (mostly obsolete):

- Ollama stays the local primary and bypasses the Telegram/Tor proxy.
- Ollama timeout defaults to 8 seconds; transient timeout failures enter a short cooldown.
- Ollama keeps the selected model warm for 10 minutes.
- Default fast model is `qwen3:8b`; smart model remains `qwen3:14b`, while both remain configurable.
- OpenAI quota/billing exhaustion remains a long cooldown condition.
- Admin refresh/section rendering ignores Telegram `message is not modified`.

**Current state (post `75b6d49`):**

- Single provider: RouterAI (`routerai.ru`, OpenAI-compatible, hosted in RU — no proxy).
- `ROUTERAI_API_KEY` in `.env` is required; missing key = all AI features fail.
- Smart model auto-selection: `ROUTERAI_SMART_MODEL` kicks in at `max_tokens >= 700`.
- Admin panel edits key/model at runtime, stored in `app_settings` (DB > .env priority).
- Billing/quota 429 → long cooldown (not a permanent block).
- `update.sh` aborts if `BOT_TOKEN` is missing and warns if `ROUTERAI_API_KEY` is empty in `.env` (the key may also live in `app_settings` via the admin panel).
