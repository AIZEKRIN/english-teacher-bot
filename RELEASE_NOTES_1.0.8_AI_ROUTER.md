# Release 1.0.8 AI Router Fix

- Separate Ollama local timeout from cloud AI timeout.
- Improved Ollama diagnostics.
- OpenAI insufficient_quota / exhausted credits are not treated as temporary retries.
- Router logs now show retryable state.
