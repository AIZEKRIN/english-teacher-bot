# English Teacher Bot — Product Build

## Windows quick test
1. Copy `.env.example` to `.env` and set `BOT_TOKEN`.
2. Install Python 3.12–3.14 and FFmpeg.
3. `pip install -r requirements.txt`
4. `python doctor.py`
5. `python -m pytest -q`
6. `python -m src.main`

## Voice tuning
`WHISPER_MODEL=base`, `WHISPER_BEAM_SIZE=2`, `WHISPER_VAD_FILTER=true`. Use `tiny` for maximum CPU speed.

## Production
`docker compose -f docker-compose.prod.yml up -d --build` after setting `POSTGRES_PASSWORD` and `.env`. Run `alembic upgrade head` once against the production database.

## Health
`GET /health` on port 8080.

## AI Router (RouterAI only)

Since commit `75b6d49` the bot uses a single cloud AI provider — RouterAI (OpenAI-compatible, RU hosting, no proxy needed on VPS). Set `ROUTERAI_API_KEY` in `.env`; without it all AI features fail. See `AI_ROUTER.md` for configuration, smart-model selection and admin runtime overrides.
