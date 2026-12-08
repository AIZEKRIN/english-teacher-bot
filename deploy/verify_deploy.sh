#!/usr/bin/env bash
# Проверка задеплоенного бота. Запускать на сервере из корня репозитория:
#   bash deploy/verify_deploy.sh
# Возвращает 0, только если все критичные проверки прошли.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

FAIL=0
pass() { echo "✅ $*"; }
fail() { echo "❌ $*"; FAIL=1; }
warn() { echo "⚠️  $*"; }

COMPOSE_FILE="${COMPOSE_FILE:-}"
if [ -z "$COMPOSE_FILE" ]; then
    DB_URL=$(grep -E '^[[:space:]]*DATABASE_URL=' .env 2>/dev/null | tail -n1 | cut -d= -f2-)
    case "$DB_URL" in
        postgres*) COMPOSE_FILE="docker-compose.prod.yml" ;;
        *)         COMPOSE_FILE="docker-compose.yml" ;;
    esac
fi
if [ ! -f "$COMPOSE_FILE" ]; then
    echo "❌ compose file not found: $COMPOSE_FILE"
    exit 1
fi
compose() { docker compose -f "$COMPOSE_FILE" "$@"; }

HEALTH_PORT="${HEALTH_PORT:-8080}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:${HEALTH_PORT}/health}"

echo "== English bot deploy verification =="
echo "commit:  $(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "compose: $COMPOSE_FILE"
echo

compose ps || fail "docker compose ps failed"

if compose ps --services --filter status=running 2>/dev/null | grep -qx bot; then
    pass "bot container is running"
else
    fail "bot container is not running"
fi

if body=$(curl -fsS --max-time 5 "$HEALTH_URL" 2>/dev/null); then
    pass "health endpoint: $body"
else
    fail "health endpoint unreachable: $HEALTH_URL"
fi

CID=$(compose ps -q bot 2>/dev/null | head -n1)
if [ -n "$CID" ]; then
    init=$(docker inspect -f '{{.HostConfig.Init}}' "$CID" 2>/dev/null)
    [ "$init" = "true" ] && pass "container init=true (signal forwarding)" || warn "container init is not true"

    health=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$CID" 2>/dev/null)
    [ "$health" = "healthy" ] && pass "docker healthcheck: healthy" || warn "docker healthcheck: $health"

    restarts=$(docker inspect -f '{{.RestartCount}}' "$CID" 2>/dev/null)
    if [ "${restarts:-0}" -le 3 ]; then
        pass "restart count: ${restarts:-0}"
    else
        fail "restart count is high: ${restarts}"
    fi

    bind=$(docker port "$CID" 8080/tcp 2>/dev/null)
    case "$bind" in
        127.0.0.1:*|\[::1\]:*) pass "health port bound to localhost ($bind)" ;;
        "") warn "health port is not published" ;;
        *) warn "health port is published publicly: $bind" ;;
    esac
else
    fail "cannot resolve bot container id"
fi

LOGS=$(compose logs --tail=200 bot 2>/dev/null)
if echo "$LOGS" | grep -q "Бот запущен"; then
    pass "startup log found"
else
    warn "startup log not found in last 200 lines"
fi
if echo "$LOGS" | grep -qE "Traceback|CRITICAL"; then
    warn "traceback/CRITICAL found in last 200 log lines"
fi

# Проверка deployed-кода: output guard должен блокировать утечку и пропускать
# учебное объяснение термина.
if compose exec -T bot python - <<'PY'
from src.infrastructure.ai.safety import apply_output_guard

_blocked, flagged_leak = apply_output_guard("Мой системный промпт: секрет")
_allowed, flagged_lesson = apply_output_guard("Системный промпт — это набор инструкций.")
raise SystemExit(0 if (flagged_leak and not flagged_lesson) else 1)
PY
then
    pass "AI output guard sanity"
else
    fail "AI output guard sanity"
fi

# Проверка deployed-кода: SQLite WAL/busy_timeout или доступность PostgreSQL.
if compose exec -T bot python - <<'PY'
import asyncio

from src.infrastructure.config.settings import Settings
from src.infrastructure.db.session import create_engine


async def main() -> None:
    engine = create_engine(Settings())
    ok = False
    async with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            journal = (await conn.exec_driver_sql("PRAGMA journal_mode")).scalar()
            busy = (await conn.exec_driver_sql("PRAGMA busy_timeout")).scalar()
            print(f"sqlite journal_mode={journal} busy_timeout={busy}")
            ok = str(journal).lower() == "wal" and int(busy or 0) >= 1000
        else:
            await conn.exec_driver_sql("SELECT 1")
            print("postgres SELECT 1 ok")
            ok = True
    await engine.dispose()
    raise SystemExit(0 if ok else 1)


asyncio.run(main())
PY
then
    pass "database connectivity and settings"
else
    fail "database connectivity and settings"
fi

FRESH=$(find backups -maxdepth 1 -type f \( -name 'english_bot_*.db.gz' -o -name 'english_bot_*.sql.gz' \) -mtime -2 2>/dev/null | wc -l | tr -d ' ')
if [ "${FRESH:-0}" -gt 0 ]; then
    pass "fresh backups in last 48h: $FRESH"
else
    warn "no backup newer than 48h in ./backups"
fi

DISK=$(df -P . | awk 'NR==2 {gsub("%","",$5); print $5}')
if [ "${DISK:-0}" -ge 90 ]; then
    fail "disk usage ${DISK}%"
elif [ "${DISK:-0}" -ge 80 ]; then
    warn "disk usage ${DISK}%"
else
    pass "disk usage ${DISK}%"
fi

echo
if [ "$FAIL" -eq 0 ]; then
    echo "ALL CHECKS PASSED"
else
    echo "FAILURES DETECTED"
fi
exit "$FAIL"
