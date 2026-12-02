# 1.0.5 — AI Router

Built on top of the existing 1.0.4-admin archive without replacing application handlers or the existing AIService contract.

## Added

- Health-aware AI Router.
- Ollama local provider.
- Gemini provider through Google's official OpenAI-compatible endpoint.
- OpenAI provider retained as cloud fallback.
- Provider cooldowns after failures.
- Provider health checks from admin panel.
- Provider request/latency/token counters for the current bot process.
- Admin AI screen now shows provider status and routing mode.
- `.env.example` with all router settings.
- Automated router fallback tests.

## Fixed

- Ollama HTTP traffic explicitly bypasses proxy/environment proxy settings.
- Replaced the nonstandard `httpx2[socks]` dependency with standard `httpx[socks]` for OpenAI-compatible SOCKS support.

## Preserved

- Existing `/admin`, `/help`, `/profile`, `/stats` command behavior.
- Existing user quota/AI usage database tracking.
- Existing duel scheduler and product features.
- Existing STT/TTS and learning services.


## 1.0.6 — streak consistency fix
- Fixed `UserService.touch()` for legacy users with `last_activity=None`: it no longer double-increments a streak that was initialized at registration.
- Preserved existing registration semantics (`streak=1`, `max_streak=1`).
