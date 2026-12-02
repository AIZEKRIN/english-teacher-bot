# ═══════════════════════════════════════════════
# English Teacher Bot — Dockerfile
# ═══════════════════════════════════════════════
FROM python:3.12-slim AS base

# ─── Системные зависимости ───
# ffmpeg — для конвертации аудио (TTS)
# git — на случай, если понадобится pip install из VCS
# curl — healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        git \
        curl \
    && rm -rf /var/lib/apt/lists/*

# ─── Рабочая директория ───
WORKDIR /app

# ─── Python-зависимости ───
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ─── Код приложения ───
COPY src/ ./src/
COPY doctor.py ./
COPY pyproject.toml alembic.ini ./
COPY alembic/ ./alembic/
COPY docker-entrypoint.sh ./

# ─── Данные (SQLite + логи) — через volume ───
RUN mkdir -p /app/data /app/logs

# ─── Непривилегированный пользователь ───
RUN useradd -m -u 1000 botuser && chown -R botuser:botuser /app
USER botuser

# ─── Точка входа ───
ENTRYPOINT ["/app/docker-entrypoint.sh"]