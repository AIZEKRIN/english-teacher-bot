# English Teacher Bot 1.0.1 — production hotfix

## Fixed
- OpenAI requests can use SOCKS5/HTTP proxy via `OPENAI_PROXY`; if omitted, `TELEGRAM_PROXY` is reused.
- OpenAI client uses a persistent HTTPX2 client and `max_retries=0` at SDK level so application-level retry policy is deterministic.
- HTTP 403 region/territory errors are not retried and are converted into a clear user-facing error.
- Other 4xx errors are not retried.
- Startup now initializes minimum lesson/test content automatically, so duels do not start with an empty question database.
- Added `doctor.py` for local environment diagnostics.
- Added `httpx2[socks]` dependency for SOCKS proxy support.

## Voice
STT remains local (`faster-whisper`). The failure shown in the production log was after successful transcription; this release fixes the cloud-AI routing path.

## Important
Set:
- `TELEGRAM_PROXY=socks5://127.0.0.1:9150` if Telegram uses Tor.
- Leave `OPENAI_PROXY=` empty to reuse the Telegram proxy, or set a dedicated proxy explicitly.
- `OPENAI_API_KEY=...` only if cloud fallback is required.

Local Ollama remains preferred when its configured model is available.
