#!/bin/bash
# ═══════════════════════════════════════════════
# Бэкап базы бота. Поддерживает SQLite и PostgreSQL.
# Пути вычисляются от каталога скрипта (раньше был жёсткий /root/english-teacher-bot).
# Хранит 14 последних SQLite-копий или 7 последних pg_dump.
# Запуск: bash backup.sh   (update.sh вызывает его автоматически)
# ═══════════════════════════════════════════════
set -u
BASE="$(cd "$(dirname "$0")" && pwd)"
DEST="${BACKUP_DIR:-$BASE/backups}"
STAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p "$DEST"

DB_URL=$(grep -E '^[[:space:]]*DATABASE_URL=' "$BASE/.env" 2>/dev/null | tail -n1 | cut -d= -f2-)

case "$DB_URL" in
    postgres*)
        # В docker-compose.prod.yml база — сервис postgres (english/english).
        COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
        OUT="$DEST/english_bot_$STAMP.sql.gz"
        if ! docker compose -f "$COMPOSE_FILE" exec -T postgres \
            pg_dump -U english -d english | gzip > "$OUT"; then
            echo "[backup] pg_dump failed"
            rm -f "$OUT"
            exit 1
        fi
        ls -1t "$DEST"/english_bot_*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm -f
        echo "[backup] OK (postgres): $OUT"
        ;;
    *)
        DB="$BASE/data/english_bot.db"
        if [ ! -f "$DB" ]; then
            echo "[backup] DB not found: $DB"
            exit 1
        fi
        OUT="$DEST/english_bot_$STAMP.db"
        # Консистентная копия через sqlite3 .backup (безопасно при работающем боте).
        if command -v sqlite3 >/dev/null 2>&1; then
            sqlite3 "$DB" ".backup '$OUT'"
        else
            # Фолбэк: копия через python (sqlite3 backup API).
            python3 - "$DB" "$OUT" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close(); src.close()
PY
        fi
        gzip -f "$OUT"
        # Ротация: храним 14 последних.
        ls -1t "$DEST"/english_bot_*.db.gz 2>/dev/null | tail -n +15 | xargs -r rm -f
        echo "[backup] OK (sqlite): $OUT.gz"
        ;;
esac
