# Deployment details

## Docker Compose (recommended for submission)

```bash
cp .env.example .env
# Set OPENAI_API_KEY, SECRET_KEY, ENCRYPTION_KEY
docker compose up --build
```

The backend container bootstraps legacy `create_all` databases, runs
`python -m alembic upgrade head`, and then starts Uvicorn. For local non-Docker
development, run `python scripts/bootstrap_db.py` followed by
`python -m alembic upgrade head` from `backend/` before starting the API.

Services:

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| OpenAPI docs | http://localhost:8000/docs |
| Health | http://localhost:8000/api/health |

Published agents are available at `http://localhost:3000/a/{slug}`.

## Environment checklist

- `OPENAI_API_KEY` — required for STT / LLM / TTS / embeddings
- `SECRET_KEY` — JWT signing
- `ENCRYPTION_KEY` — credential encryption material (32+ chars)
- `APP_ENV=production` — enables fail-fast validation for production secrets
- `DATABASE_URL` — Postgres in Docker; SQLite OK for local demos
- `REDIS_URL` — shared rate limits and session locks; local fallback is intended only for development
- `CORS_ORIGINS` — comma-separated hosted frontend origins

## Hosted deployment requirements

- Configure the backend service to expose `0.0.0.0:$PORT`.
- Build the frontend with `NEXT_PUBLIC_API_URL` pointing to the hosted backend,
  never `localhost`.
- Use managed Postgres and Redis. The application stores uploaded document blobs
  in Postgres; do not depend on a container filesystem for persistent data.
- Set strong, unique `SECRET_KEY` and `ENCRYPTION_KEY` values and keep `DEBUG=false`.

## Application access (fill after you host)

- Live URL: _(add after deploying to your VPS / Render / Railway / etc.)_
- Demo account: register via `/register` or document a seed user if you create one
- GitHub repo: rename to `StudentName-Q2` and make public

## Notes

Telephony is intentionally out of scope. Browser voice (mic + VAD + TTS playback) is the mandatory path.
