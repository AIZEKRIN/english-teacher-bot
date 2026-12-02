# English Bot v1.0.8.1 AI Stability Patch

Changes:
- OpenAI quota exhaustion is treated as a permanent unavailable state, not a temporary outage.
- Router avoids wasting Telegram response time on exhausted OpenAI credits.
- Ollama remains the primary local AI path.
- Recommended local model: qwen3:8b for faster Telegram responses; qwen3:14b for deep tasks.
