# VoxForge — AI Voice Agent Development & Deployment Platform

Complete platform to **create, configure, test, deploy, and manage** browser-based AI voice agents (Studio Lite LLP AI Intern Assignment).

Inspired by platforms like Dograh: agents listen (STT), reason (LLM + RAG + tools), and speak (TTS) with real-time turn-taking, VAD, and barge-in.

## Demo video

Walkthrough of landing → auth → agent setup → knowledge/tools → playground → publish → analytics (~2 min, with spoken explanation):

**[▶ Watch demo (`docs/demo/voxforge-demo.mp4`)](docs/demo/voxforge-demo.mp4)**

<video src="docs/demo/voxforge-demo.mp4" controls width="100%"></video>

<p align="center">
  <img src="docs/screenshots/landing.png" alt="VoxForge landing" width="48%" />
  <img src="docs/screenshots/playground.png" alt="Voice playground" width="48%" />
</p>
<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="Dashboard" width="48%" />
  <img src="docs/screenshots/analytics.png" alt="Analytics" width="48%" />
</p>

Regenerate the video anytime:

```bash
python docs/demo/generate_demo_video.py
```

## Features

| Module | Capability |
|--------|------------|
| Agent management | CRUD, prompts, personality, model/voice settings |
| LLM integration | OpenAI (default), configurable models & temperature |
| Speech (STT/TTS) | Whisper transcription + OpenAI TTS voices |
| Real-time voice | Browser mic, VAD, push-to-talk, barge-in, bounded HTTP voice turns |
| Knowledge / RAG | PDF/DOCX/TXT upload, chunking, embeddings, retrieval |
| Tools | Builtin tools + confirmation for sensitive actions |
| Playground | Live transcript, debug latency, confirm tools |
| Deploy | Publish public page at `/a/{slug}` |
| Analytics | Sessions, messages, latency, errors, history |
| Security | JWT auth, encrypted credential storage, Docker deploy |

## Stack

- **Frontend:** Next.js 15 + TypeScript + Tailwind
- **Backend:** FastAPI + SQLAlchemy async
- **Database:** PostgreSQL
- **Cache:** Redis
- **Realtime:** HTTP multipart audio turns with client-side VAD and local barge-in
- **AI:** OpenAI Whisper / Chat / TTS / Embeddings

## Quick start (Docker)

1. Copy env and set your OpenAI key:

```bash
cp .env.example .env
# edit OPENAI_API_KEY=sk-...
```

2. Build and run:

```bash
docker compose up --build
```

3. Open:

- Frontend: http://localhost:3000  
- API docs: http://localhost:8000/docs  
- Health: http://localhost:8000/api/health  

## Local development

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Option A — Postgres + Redis via Docker
docker compose up -d db redis
# set DATABASE_URL=postgresql+asyncpg://voiceagent:voiceagent@localhost:5432/voiceagent

# Option B — SQLite (no Docker required for API)
# set DATABASE_URL=sqlite+aiosqlite:///./voiceagent.db

cd backend
python scripts/bootstrap_db.py
python -m alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
# optional: set NEXT_PUBLIC_API_URL / NEXT_PUBLIC_WS_URL
npm run dev
```

### Tests

```bash
cd backend
pytest -q
```

## Environment variables

See [`.env.example`](.env.example).

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | JWT signing |
| `ENCRYPTION_KEY` | Fernet key material for stored API credentials |
| `DATABASE_URL` | Async SQLAlchemy URL (`postgresql+asyncpg://...`) |
| `REDIS_URL` | Redis connection |
| `OPENAI_API_KEY` | STT / LLM / TTS / embeddings |
| `CORS_ORIGINS` | Comma-separated allowed origins |

## Usage flow

1. Register at `/register`
2. Create an agent under **Agents**
3. Upload knowledge docs and attach tools
4. Open **Playground** — speak or type
5. **Publish** the agent → share `/a/{slug}`
6. Review **Analytics** for sessions and latency

## Repository layout

```
├── backend/           # FastAPI app
├── frontend/          # Next.js app
├── docs/
│   ├── demo/          # Demo MP4 + frame generator
│   └── screenshots/   # README preview images
├── docker-compose.yml
├── .env.example
└── README.md
```

## Documentation

- [R&D document](docs/rnd.md)
- [Architecture](docs/architecture.md)
- [Testing & evaluation](docs/testing-eval.md)
- [Demo video notes](docs/demo-video.md)
- [Deployment details](docs/deployment.md)

## GitHub submission name

Rename / publish the repository as `StudentName-Q2` per assignment requirements (replace `StudentName` with your name).

## License

Assignment / educational use.
