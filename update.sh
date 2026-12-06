#!/bin/bash
# ═══════════════════════════════════════════════
# Обновление бота на сервере: pull → build → restart → health-check → авто-откат.
# Использование: bash update.sh   (или по cron каждые 5 минут)
# ═══════════════════════════════════════════════
set -u
cd "$(dirname "$0")"

LOG_TAG="[update]"
HEALTH_URL="http://localhost:8080/health"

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

if ! docker compose up -d --build; then
    echo "$LOG_TAG build failed, rolling back to $prev_commit"
    git reset --hard "$prev_commit" --quiet
    docker compose up -d --build
    exit 1
fi

# Ждём подъёма health до 90 секунд.
ok=0
for i in $(seq 1 18); do
    sleep 5
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then ok=1; break; fi
done

if [ "$ok" != "1" ]; then
    echo "$LOG_TAG health check FAILED after update, rolling back to $prev_commit"
    git reset --hard "$prev_commit" --quiet
    docker compose up -d --build
    exit 1
fi

echo "$LOG_TAG update OK: now at $new_commit"