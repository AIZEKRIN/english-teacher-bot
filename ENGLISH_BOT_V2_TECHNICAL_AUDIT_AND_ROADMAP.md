# ENGLISH BOT V2 --- Technical Audit & Development Roadmap

## Главный вывод

Проект не требует полного переписывания.

Стратегия:

STABILIZE → REFACTOR → TEST → DEPLOY → GROW

------------------------------------------------------------------------

## 1. Текущее состояние проекта

Метрики аудита:

-   Files: 120
-   Python files: 94
-   Python lines: 12193
-   Functions: 565
-   Async functions: 348
-   Classes: 89

Оценка:

-   Architecture: 8/10
-   Code quality: 7/10
-   Security: 6/10
-   Production readiness: 6/10
-   Product potential: 9/10

------------------------------------------------------------------------

# 2. P0 Critical Tasks

## Secrets Security

Чеклист:

-   [ ] Проверить утечки токенов
-   [ ] Проверить .env
-   [ ] Проверить Git history
-   [ ] Перевыпустить раскрытые ключи
-   [ ] Использовать environment secrets

## Async Safety

Проверить:

-   requests()
-   time.sleep()
-   blocking I/O
-   subprocess

Исправлять через:

-   async clients
-   asyncio.to_thread
-   queues

## Background Tasks

Проверить:

-   create_task
-   scheduler jobs
-   graceful shutdown

------------------------------------------------------------------------

# 3. Архитектурный рефакторинг

## duels.py

Проблемы:

-   высокая сложность;
-   смешение Telegram слоя и бизнес-логики;
-   сложные функции.

План:

Оставить:

-   Telegram handlers
-   вызовы сервисов

Перенести:

-   duel_service.py
-   duel_question_service.py
-   rating_service.py

------------------------------------------------------------------------

## tts_service.py

Риски:

-   нагрузка;
-   блокировка event loop;
-   отсутствие кеширования.

Новая структура:

voice/

-   tts_provider.py
-   audio_converter.py
-   voice_cache.py
-   voice_queue.py
-   voice_service.py

------------------------------------------------------------------------

## main.py

Должен отвечать только за:

-   сборку приложения;
-   DI;
-   запуск;
-   shutdown.

------------------------------------------------------------------------

# 4. Database

Проверить:

-   session lifecycle
-   transactions
-   indexes
-   pagination

Ключевые индексы:

-   telegram_id
-   user_id
-   rating
-   created_at

------------------------------------------------------------------------

# 5. AI System

Добавить:

-   timeout
-   retry
-   fallback
-   лимиты стоимости
-   tracking usage

Развитие:

-   AI teacher
-   персональные уроки
-   анализ ошибок

------------------------------------------------------------------------

# 6. Testing

Unit:

-   domain
-   services
-   rules

Integration:

-   database
-   handlers
-   AI
-   voice

Цели:

-   30%
-   60%
-   80%

------------------------------------------------------------------------

# 7. CI/CD

Создать:

.github/workflows/test.yml

Проверки:

-   pytest
-   ruff
-   mypy

------------------------------------------------------------------------

# 8. Production Checklist

-   [ ] Docker
-   [ ] Logging
-   [ ] Monitoring
-   [ ] Backup
-   [ ] Health checks

------------------------------------------------------------------------

# 9. Product Roadmap

Retention:

-   streak
-   daily tasks
-   XP
-   levels

Engagement:

-   duels
-   rating
-   tournaments
-   achievements

Monetization:

Free: - базовое обучение - ограниченный AI

Premium: - AI teacher - voice - персональные планы - расширенная
статистика

------------------------------------------------------------------------

# План выполнения

## Этап 1 --- Стабилизация

-   [ ] Secrets
-   [ ] Async audit
-   [ ] Database audit
-   [ ] Background tasks

## Этап 2 --- Рефакторинг

-   [ ] duels.py
-   [ ] voice subsystem
-   [ ] services
-   [ ] handlers

## Этап 3 --- Production

-   [ ] Docker
-   [ ] CI/CD
-   [ ] Monitoring
-   [ ] Backup

## Этап 4 --- Рост

-   [ ] AI teacher
-   [ ] Subscriptions
-   [ ] Analytics
-   [ ] Telegram Mini App
