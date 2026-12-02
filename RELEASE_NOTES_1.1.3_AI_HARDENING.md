# Release 1.1.3 — AI Router + Admin Hardening

- Ollama stays the local primary and bypasses the Telegram/Tor proxy.
- Ollama timeout defaults to 8 seconds; transient timeout failures enter a short cooldown.
- Ollama keeps the selected model warm for 10 minutes.
- Default fast model is `qwen3:8b`; smart model remains `qwen3:14b`, while both remain configurable.
- OpenAI quota/billing exhaustion remains a long cooldown condition.
- Admin refresh/section rendering ignores Telegram `message is not modified`.
