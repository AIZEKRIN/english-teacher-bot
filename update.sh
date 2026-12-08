#!/bin/bash
# ═══════════════════════════════════════════════
# Обновление бота на сервере: pull → backup → build → restart → health → авто-откат.
# Запуск вручную: bash update.sh
# Пример cron (раз в 5 минут): */5 * * * * cd /root/english-teacher-bot && bash update.sh >> logs/update.log 2>&1
#
# Compose-файл выбирается по DATABASE_URL из .env:
#   postgres* → docker-compose.prod.yml
#   иначе     → docker-compose.yml (SQLite)
# Можно переопределить: COMPOSE_FILE=docker-compose.prod.yml bash update.sh
# ═══════════════════════════════════════════════
set -u
cd "$(dirname "$0")"

LOG_TAG="[update]"
HEALTH_PORT="${HEALTH_PORT:-8080}"
HEALTH_URL="${HEALTH_URL:-http://localhost:${HEALTH_PORT}/health}"

if [ -z "${COMPOSE_FILE:-}" ]; then
    DB_URL=$(grep -E '^[[:space:]]*DATABASE_URL=' .env 2>/dev/null | tail -n1 | cut -d= -f2-)
    case "$DB_URL" in
        postgres*) COMPOSE_FILE="docker-compose.prod.yml" ;;
        *)         COMPOSE_FILE="docker-compose.yml" ;;
    esac
fi
if [ ! -f "$COMPOSE_FILE" ]; then
    echo "$LOG_TAG ABORT: compose file not found: $COMPOSE_FILE"
    exit 1
fi
compose() { docker compose -f "$COMPOSE_FILE" "$@"; }
echo "$LOG_TAG compose file: $COMPOSE_FILE"

prev_commit=$(git rev-parse HEAD)
git fetch origin main --quiet || { echo "$LOG_TAG fetch failed"; exit 1; }
new_commit=$(git rev-parse origin/main)

if [ "$prev_commit" = "$new_commit" ]; then
    echo "$LOG_TAG already up to date ($prev_commit)"
    exit 0
fi

echo "$LOG_TAG updating $prev_commit -> $new_commit"

# ─── Fail-fast: BOT_TOKEN обязателен ДО деплоя (без него бот не подключится). ───
# ROUTERAI_API_KEY может легально храниться в БД (админка → app_settings),
# поэтому его отсутствие в .env — предупреждение, а не блокировка деплоя.
if [ ! -f .env ]; then
    echo "$LOG_TAG ABORT: .env not found"
    exit 1
fi
if ! grep -qE '^[[:space:]]*BOT_TOKEN=[^[:space:]]+' .env; then
    echo "$LOG_TAG ABORT: BOT_TOKEN is not set in .env"
    exit 1
fi
if ! grep -qE '^[[:space:]]*ROUTERAI_API_KEY=[^[:space:]]+' .env; then
    echo "$LOG_TAG WARNING: ROUTERAI_API_KEY is empty in .env — AI features will not work"
    echo "$LOG_TAG WARNING: unless the key was saved via the admin panel (app_settings in DB)"
fi

# Бэкап базы ПЕРЕД обновлением — данные защищены при любом деплое.
if [ -f backup.sh ]; then
    bash backup.sh || echo "$LOG_TAG backup failed (continuing update)"
fi

git reset --hard origin/main --quiet

if ! compose up -d --build; then
    echo "$LOG_TAG build failed, rolling back to $prev_commit"
    git reset --hard "$prev_commit" --quiet
    compose up -d --build
    exit 1
fi

# Ждём подъёма health до 90 секунд.
ok=0
for _ in $(seq 1 18); do
    sleep 5
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then ok=1; break; fi
done

if [ "$ok" != "1" ]; then
    echo "$LOG_TAG health check FAILED after update, rolling back to $prev_commit"
    git reset --hard "$prev_commit" --quiet
    compose up -d --build
    exit 1
fi

echo "$LOG_TAG update OK: now at $new_commit"
