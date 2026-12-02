# English Teacher Bot 1.1.0

## Что обновлено

- Локальный Ollama использует `OLLAMA_FAST_MODEL` для коротких ответов и
  `OLLAMA_SMART_MODEL` для глубоких генераций от 700 запрошенных output-токенов.
- Health Ollama проверяет наличие обеих настроенных моделей.
- Ошибки billing/quota у облачного AI переводятся в 24-часовой cooldown,
  а не выключают провайдер навсегда до перезапуска.
- Админ-панель показывает причину и остаток cooldown для billing/quota.
- Добавлены `setup_and_run.bat` и `health_check.bat`.
- Версия Python-пакета повышена до 1.1.0.
- Существующая архитектура, миграции, Knowledge Map, прогресс, дуэли,
  scheduler, health, AI quotas и production Docker сохранены.

## Запуск Windows

```bat
setup_and_run.bat
```

Архив не содержит `.venv`, `.env`, базы, логи и веса моделей.
