# English Teacher Bot 1.0.0

Production-oriented release built from the supplied project archive.

## Included
- Telegram bot core and all current routers/features.
- XP/ranks/streak/achievements progression wired to successful learning actions.
- Lesson completion persisted to `user_progress`.
- Duel/tournament persistence and safer concurrent inserts.
- AI client with reusable HTTP clients, Ollama TTL health checks and OpenAI fallback.
- STT/TTS voice pipeline.
- SQLite default configuration and PostgreSQL-compatible configuration path.
- Automatic DB table initialization at startup.
- Scheduler and graceful shutdown.
- Docker and Windows launch scripts.
- Existing automated test suite plus regression coverage for rank transitions.

## Security
`.env`, databases and logs are intentionally excluded from this release archive. Configure secrets locally from `.env.example`.

## 1.0.2 hardening

- Добавлена адаптивная первичная диагностика A1–C2.
- Результат placement test сохраняется отдельно от основного пользователя.
- Уроки фильтруются вокруг текущего уровня ученика.
- Добавлены базовые уровни A2–C2 в bootstrap-каталог для персональной траектории.
- `pytest.ini` удалён: настройки тестов теперь находятся в `pyproject.toml`.
- setup устанавливает dev-зависимости и тесты автоматически.
- Добавлен GitHub Actions CI для Python 3.12/3.13/3.14.
- Убран двойной UnitOfWork из `/start`.

## 1.0.2 — Adaptive Learning hardening

- Добавлен реальный сбор ошибок ученика из тестов в `user_mistakes`.
- Профиль теперь показывает предварительный CEFR-уровень, карту навыков и последние ошибки.
- Рекомендации уроков не предлагают уже завершённые уроки повторно без необходимости.
- Добавлена повторная диагностика уровня через кнопку «Пройти диагностику заново».
- AI-чат, voice-chat, roleplay и проверка эссе получают краткий контекст уровня/навыков/ошибок ученика и адаптируют сложность.
- Добавлены unit-тесты персонализации AI.

## Adaptive Learning Engine / Knowledge Map
- Added persistent `knowledge_nodes` and per-user `learner_knowledge` mastery state.
- Added adaptive lesson selection based on weak topics, review due date, and CEFR proximity.
- Every lesson-test answer now updates mastery and a lightweight spaced-review interval.
- Added `🧠 Knowledge Map` screen with mastery bars and next-step recommendations.
- Existing placement remains a preliminary CEFR estimate; Knowledge Map continuously refines learning signals from real practice.
