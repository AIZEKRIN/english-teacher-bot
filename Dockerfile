# ═══════════════════════════════════════════════
# English Teacher Bot — Dockerfile
# ═══════════════════════════════════════════════
FROM python:3.12-slim AS base

# ─── Системные зависимости ───
# ffmpeg — для конвертации аудио (TTS)
# git — на случай, если понадобится pip install из VCS
# curl — healthcheck
# HTTPS-зеркала + ретраи: HTTP deb.debian.org часто отдаёт 400 через
# прозрачные прокси провайдеров РФ; Acquire::Retries сглаживает сетевые сбои.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && echo 'Acquire::Retries "5";' > /etc/apt/apt.conf.d/80-retries \
    && apt-get update && apt-get install -y --no-install-recommends \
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
COPY doctor.py seed_tests.py seed_lessons.py ./
COPY pyproject.toml alembic.ini ./
COPY alembic/ ./alembic/
COPY docker-entrypoint.sh ./

# ─── Данные (SQLite + логи) — через volume ───
RUN mkdir -p /app/data /app/logs

# ─── Непривилегированный пользователь ───
RUN useradd -m -u 1000 botuser && chown -R botuser:botuser /app \
    && chmod +x /app/docker-entrypoint.sh
USER botuser

# ─── Точка входа ───
ENTRYPOINT ["/app/docker-entrypoint.sh"]