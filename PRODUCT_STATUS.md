# English Teacher Bot — Product Build

This build consolidates learner progress around Knowledge Map, adds durable duel deadlines, voice tuning, learner memory, AI usage quotas infrastructure, progress analytics, content metadata, and Alembic migration infrastructure.

## Run
`python doctor.py`
`python -m pytest -q`
`python -m src.main`

## Production
Use `docker compose up -d --build`. Set `USE_ALEMBIC=true` and run `alembic upgrade head` for an existing production database.
