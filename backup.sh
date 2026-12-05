#!/bin/bash
# ═══════════════════════════════════════════════
# Ежедневный бэкап SQLite-базы бота (cron 3:30).
# Хранит 14 последних копий в /root/english-teacher-bot/backups.
# ═══════════════════════════════════════════════
set -u
BASE="/root/english-teacher-bot"
DB="$BASE/data/english_bot.db"
DEST="$BASE/backups"
mkdir -p "$DEST"

if [ ! -f "$DB" ]; then
    echo "[backup] DB not found: $DB"
    exit 1
fi

STAMP=$(date +%Y%m%d_%H%M%S)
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
echo "[backup] OK: $OUT.gz ($(du -h "$OUT.gz" | cut -f1))"