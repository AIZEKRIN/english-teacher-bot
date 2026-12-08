# Деплой English Teacher Bot на VPS

Инструкция для Ubuntu 22.04/24.04. Бот работает в Docker (polling, без домена).

## 0. Что нужно

- VPS: минимум 1 CPU, 2 GB RAM, 20 GB SSD.
- Дата-центр в стране, где доступен Telegram (Германия, Нидерланды, Финляндия) — тогда прокси не нужен.
- SSH-доступ к серверу.
- Токен бота от @BotFather и ваш Telegram ID (для `ADMIN_IDS`).

## 1. Установка Docker

```bash
apt update && apt upgrade -y
apt install -y git curl
curl -fsSL https://get.docker.com | sh
docker compose version
```

## 2. Код и .env

```bash
git clone https://github.com/AIZEKRIN/english-teacher-bot.git
cd english-teacher-bot
cp .env.example .env
nano .env
```

Обязательно:

```dotenv
BOT_TOKEN=123456789:AA...
ADMIN_IDS=111111111
```

Ключ RouterAI можно не писать в `.env`: он сохраняется из админ-панели в БД
(`ROUTERAI_API_KEY` в `.env` — запасной вариант).

Для PostgreSQL-варианта добавьте:

```dotenv
POSTGRES_PASSWORD=<длинный случайный пароль>
```

## 3. Выбор базы

| Файл | База | Когда использовать |
|---|---|---|
| `docker-compose.yml` | SQLite (`./data/english_bot.db`) | по умолчанию, малый/средний трафик |
| `docker-compose.prod.yml` | PostgreSQL 16 + ежедневный `pg_dump` | несколько воркеров, растущая нагрузка |

`update.sh` определяет файл по `DATABASE_URL` из `.env`
(`postgres*` → prod-файл, иначе SQLite). Переопределение:

```bash
COMPOSE_FILE=docker-compose.prod.yml bash update.sh
```

## 4. Первый запуск

SQLite:

```bash
docker compose up -d --build
```

PostgreSQL:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Проверка:

```bash
docker compose ps
curl -fsS http://localhost:8080/health
docker compose exec bot python doctor.py
```

В логах должно быть `Бот запущен`:

```bash
docker compose logs -f --tail=100 bot
```

## 5. Обновление

```bash
bash update.sh
```

Скрипт: `git fetch` → проверка `BOT_TOKEN` → бэкап → `git reset --hard origin/main`
→ `docker compose up -d --build` → health-check 90 сек → авто-откат при ошибке.
Перед обновлением убедитесь, что рабочая копия не содержит локальных правок:
`update.sh` делает `git reset --hard`.

Автообновление по cron (раз в 5 минут):

```cron
*/5 * * * * cd /root/english-teacher-bot && bash update.sh >> logs/update.log 2>&1
```

## 6. Бэкапы

`backup.sh` сам выбирает SQLite или PostgreSQL по `DATABASE_URL` из `.env`.
Пути считаются от каталога скрипта, копии лежат в `./backups`.

```bash
bash backup.sh
crontab -e
```

Ежедневно в 03:30:

```cron
30 3 * * * cd /root/english-teacher-bot && bash backup.sh >> logs/backup.log 2>&1
```

Ротация: 14 копий SQLite или 7 `pg_dump`. В prod-режиме дополнительно работает
контейнер `backup` (pg_dump раз в сутки, хранение 7 дней).

### Восстановление SQLite

```bash
docker compose stop bot
gunzip -c backups/english_bot_YYYYMMDD_HHMMSS.db.gz > data/english_bot.db
docker compose start bot
```

### Восстановление PostgreSQL

```bash
gunzip -c backups/english_bot_YYYYMMDD_HHMMSS.sql.gz \
  | docker compose -f docker-compose.prod.yml exec -T postgres psql -U english -d english
```

Восстановление обязательно проверяйте на копии/тестовом сервере: бэкап без
проверенного restore не считается рабочим.

## 7. Логи и диагностика

```bash
docker compose logs -f --tail=200 bot
docker compose exec bot python doctor.py
curl -fsS http://localhost:8080/health
```

`doctor.py` проверяет БД (схема + seed), каталог RouterAI и health-endpoint.

## 8. Типовые проблемы

- **`BOT_TOKEN is not set`** — токен не задан или `.env` не там, где ожидает compose.
- **`database is locked` (SQLite)** — проверьте, что не запущено два контейнера бота;
  WAL и `busy_timeout=5000` включены в `create_engine`.
- **AI не отвечает** — ключ RouterAI не задан ни в админке, ни в `.env`;
  проверьте `doctor.py` и баланс провайдера.
- **Health-check не проходит** — смотрите `docker compose logs bot`;
  порт 8080 должен быть свободен.
- **Откат после обновления** — `update.sh` вернёт предыдущий коммит и пересоберёт
  контейнер автоматически; причина будет в `logs/update.log`.

## 9. Автообновление через systemd (рекомендуется вместо cron)

Cron и systemd-таймер одновременно не включайте.

```bash
cp deploy/english-bot-update.service deploy/english-bot-update.timer /etc/systemd/system/
# если проект не в /root/english-teacher-bot — поправь APP_DIR:
nano /etc/systemd/system/english-bot-update.service
systemctl daemon-reload
systemctl enable --now english-bot-update.timer
systemctl list-timers english-bot-update.timer
```

Логи обновлений:

```bash
journalctl -u english-bot-update.service -n 100 --no-pager
```

Таймер запускает обновление каждые 5 минут (`update.sh` сам выходит, если
коммит не изменился), поэтому деплой происходит максимум через 5 минут после
пуша в `main`.

## 10. Проверка улучшений после деплоя

```bash
bash deploy/verify_deploy.sh
```

Скрипт проверяет: контейнер запущен, health отвечает, `init=true`
(корректная передача сигналов), healthcheck `healthy`, низкое число рестартов,
health-порт слушает только localhost, в логах есть «Бот запущен», output guard
блокирует утечку промпта и пропускает учебное объяснение, БД доступна и SQLite
работает в WAL, есть свежий бэкап, диск не переполнен. Успех — `ALL CHECKS PASSED`.

Ручные проверки:

```bash
# health не должен быть доступен из интернета
ss -ltnp | grep 8080          # ожидается 127.0.0.1:8080

# WAL-файл появляется после первого подключения
ls -la data/ | grep english_bot.db

# graceful shutdown: в логах должны быть остановка планировщика и выход
docker compose stop bot && docker compose logs --tail=20 bot

# бэкап и восстановление на копии (не на живой базе)
bash backup.sh && ls -lh backups/
```

Если `verify_deploy.sh` вернул `FAILURES DETECTED` — деплой не считается
успешным: смотрите `docker compose logs --tail=200 bot` и
`journalctl -u english-bot-update.service`.

## 11. Минимальная защита сервера

- `HEALTH_BIND=127.0.0.1` (по умолчанию): порт 8080 не публикуется в интернет.
- `.env` только для root: `chmod 600 .env`.
- Firewall: открыт SSH и, при необходимости, 80/443; 8080 наружу не открывать.
- Ротация логов Docker: `max-size=10m`, `max-file=3` в compose.
- Для файлов из cron — `deploy/logrotate-english-bot` в `/etc/logrotate.d/`.
- Бэкап ежедневно + проверка restore на копии; без проверенного restore бэкап
  не считается рабочим.
- Мониторинг: `deploy/verify_deploy.sh` можно запускать по cron и отправлять
  результат в чат/почту при `FAILURES DETECTED`.
