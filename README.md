# English Teacher Bot v1.1.3

[![tests](https://github.com/AIZEKRIN/english-teacher-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/AIZEKRIN/english-teacher-bot/actions/workflows/tests.yml)
[![codecov](https://codecov.io/gh/AIZEKRIN/english-teacher-bot/branch/main/graph/badge.svg)](https://codecov.io/gh/AIZEKRIN/english-teacher-bot)

Полноценный Telegram-бот для изучения английского: уроки и тесты, словарь со SM-2, XP/ранги/стрики/достижения, дуэли, турниры, Escape Room, игры с песнями, грамматический квиз, AI-чат и голосовой режим.

## Персональная диагностика уровня

При первом `/start` бот предлагает короткий адаптивный placement test на 12 вопросов.
Сложность меняется после каждого ответа (A1–C2), результат сохраняется в отдельной
таблице профиля, а раздел «📚 Уроки» показывает материалы рядом с текущим уровнем.
Это предварительная оценка, не официальный экзамен CEFR; уровень постепенно уточняется
по реальным ответам ученика.

Команда `/level` открывает текущую оценку. Кнопка «🧭 Мой уровень» доступна из главного меню.

## Что исправлено в production-сборке

- безопасная конфигурация без секретов в репозитории;
- SQLite по умолчанию и корректный engine для SQLite/PostgreSQL;
- автоматическая инициализация таблиц при старте;
- UTC для серверного времени;
- безопасные nested transactions при гонках уникальных записей;
- корректное определение старого/нового ранга;
- XP начисляется за завершённые игровые действия;
- прохождение урока сохраняется в `user_progress`;
- достижения за идеальный тест и Escape Room;
- AI-клиент: единственный провайдер RouterAI, долгоживущие HTTP-клиенты, cooldown при billing/quota-ошибках;
- история AI ограничена на уровне FSM;
- rate limiter очищает устаревшие записи;
- graceful shutdown закрывает AI/DB ресурсы;
- Docker-сборка исправлена и использует volume для данных;
- тестовый набор сохранён.

## Быстрый старт Windows

Для автоматической подготовки окружения используй `setup_and_run.bat`.

1. Используй Python 3.12 для наиболее предсказуемой работы voice/STT.
2. `python -m venv .venv`
3. `.venv\Scripts\activate`
4. `pip install -r requirements.txt`
5. Скопируй `.env.example` в `.env` и задай `BOT_TOKEN`.
6. Для AI: задай `ROUTERAI_API_KEY` (ключ с routerai.ru) — RouterAI является единственным AI-провайдером.
7. Для голосового режима нужен FFmpeg; локальный STT требует `faster-whisper`.
8. Запуск: `python -m src.main` или `run.bat`.

## Tor / прокси

Прокси не обязателен. Если нужен, задай `TELEGRAM_PROXY=socks5://127.0.0.1:9150`. Бот больше не требует запуска Tor Browser сам по себе.

## Docker

```bash
cp .env.example .env
# set BOT_TOKEN
mkdir -p data logs
docker compose up -d --build
docker compose logs -f bot
```

## Тесты

```bash
python -m pytest -q
```

Актуальный набор автотестов находится в `tests/` (pytest, asyncio_mode=auto). Все runtime-зависимости перечислены в `requirements.txt`.

## CI (GitHub Actions)

Пайплайн `.github/workflows/tests.yml` запускается на каждый `push` и `pull_request`:
- **lint** — критичные правила ruff;
- **test** — матрица Python 3.12 / 3.13 / 3.14, прогон `pytest` с **покрытием** (`--cov=src`).

Покрытие пишется в страницу прогона (job summary), сохраняется артефактом `coverage-xml`
и отправляется в Codecov (бейдж выше). Упавшие тесты публикуются как GitHub-аннотации.

Дополнительно:
- `.codecov.yml` не даёт покрытию просесть (`target: auto`, допуск 1%);
- `.github/dependabot.yml` раз в неделю присылает PR с обновлением зависимостей
  и GitHub Actions — каждый PR автоматически прогоняется через CI.

### Политика покрытия

CI падает, если покрытие ниже `--cov-fail-under=84` (храповик — планка поднимается по мере развития).
Из отчёта осознанно исключено только реально неисполняемое (см. `[tool.coverage.*]` в `pyproject.toml`):
чистые ABC-интерфейсы (`interfaces/repository.py`), `__main__`-гарды и заглушки `...`.
Цифра не «натягивается»: тесты добавляются только там, где есть что проверять.
Сознательно не покрыто: реальный бутстрап `main()` (polling/Telegram) и платформенный
SAPI-движок `pyttsx3` (только Windows).

### Защита ветки `main` (branch protection)

Рекомендуется защитить `main`: обязательные статус-чеки `lint` и `test (3.12)`.
Так как пушим напрямую, оставляем `enforce_admins=false` — владелец сохраняет право
обойти проверку, остальные проходят через PR.

UI: *Settings → Branches → Add branch protection rule* → pattern `main` →
*Require status checks to pass* → добавить `lint` и `test (3.12)`.

Через `gh` CLI:

```bash
cat > protection.json <<'JSON'
{
  "required_status_checks": { "strict": true, "contexts": ["lint", "test (3.12)"] },
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null
}
JSON
gh api -X PUT repos/AIZEKRIN/english-teacher-bot/branches/main/protection --input protection.json
```

## Важно

Не помещай `.env`, базы данных, логи или API-ключи в Git. Если секрет когда-либо попал в публичный/чужой чат, ротируй его у провайдера.

## 🧠 Knowledge Map + Adaptive Learning Engine

The bot now keeps a persistent learning map for every learner.

**How it works:**
1. Placement gives a preliminary CEFR starting point.
2. Lessons/tests are represented as knowledge nodes plus four core skill nodes.
3. Each answer updates mastery (0–100), attempts, accuracy signal, streak and next review date.
4. Lesson recommendations prioritize weak or due topics while respecting proximity to the learner's CEFR level.
5. Vocabulary review also feeds the vocabulary mastery signal.
6. `🧠 Knowledge Map` shows the current map and the next recommended learning steps.

The mastery model is deliberately practical rather than a formal psychometric CEFR certification. It becomes more useful as the learner produces more real answers.
