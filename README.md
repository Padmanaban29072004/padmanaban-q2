# VoxForge

**AI Voice Agent Development & Deployment Platform**

Studio Lite LLP — AI Intern Assignment (`padmanaban-q2`)

VoxForge is a full-stack platform to **create, configure, test, publish, and monitor** browser-based AI voice agents. Agents listen (STT), reason (LLM + RAG + tools), and speak (TTS) with client-side VAD, turn-taking, and barge-in.

Inspired by platforms like [Dograh](https://dograh.com), built as a complete product — not a thin UI over a third-party voice API.

---

## Demo video

~2 minute narrated walkthrough: landing → auth → agent setup → knowledge/tools → playground → publish → analytics.

<p align="center">
  <a href="https://github.com/Padmanaban29072004/padmanaban-q2/blob/main/docs/demo/voxforge-demo.mp4">
    <img src="docs/screenshots/demo-preview.gif" alt="VoxForge demo preview — click for full narrated MP4" width="720" />
  </a>
</p>

<p align="center">
  <b><a href="https://github.com/Padmanaban29072004/padmanaban-q2/blob/main/docs/demo/voxforge-demo.mp4">▶ Play full narrated demo (MP4)</a></b>
  &nbsp;·&nbsp;
  <a href="docs/demo/voxforge-demo.mp4">Download video</a>
  &nbsp;·&nbsp;
  <a href="docs/demo-video.md">Storyboard</a>
</p>

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="Dashboard" width="32%" />
  <img src="docs/screenshots/playground.png" alt="Playground" width="32%" />
  <img src="docs/screenshots/analytics.png" alt="Analytics" width="32%" />
</p>
<p align="center">
  <img src="docs/screenshots/agent-config.png" alt="Agent config" width="32%" />
  <img src="docs/screenshots/public-agent.png" alt="Published agent" width="32%" />
</p>

Regenerate the demo anytime:

```bash
python docs/demo/generate_demo_video.py
```

---

## Features

| Module | Capability |
|--------|------------|
| **Agent management** | Create, edit, delete agents — name, personality, system prompt, model & voice |
| **LLM integration** | OpenAI by default; configurable model & temperature; conversation context |
| **Speech (STT / TTS)** | Whisper transcription + OpenAI TTS voices |
| **Real-time voice** | Browser mic, VAD, push-to-talk, barge-in, bounded HTTP voice turns |
| **Knowledge / RAG** | PDF / DOCX / TXT upload, chunking, embeddings, retrieval |
| **Tools** | Builtin tools + confirmation flow for sensitive actions |
| **Playground** | Live transcript, latency debug, tool confirmation before publish |
| **Deploy** | Publish a public page at `/a/{slug}` |
| **Analytics** | Sessions, messages, latency, errors, conversation history |
| **Security** | JWT auth, encrypted credential storage, Docker deployment |

---

## Tech stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js 15, TypeScript, Tailwind CSS |
| Backend | FastAPI, SQLAlchemy (async) |
| Database | PostgreSQL (SQLite supported for local demos) |
| Cache | Redis (local in-memory fallback in development) |
| Voice turns | HTTP multipart audio + client VAD / barge-in |
| AI | OpenAI Whisper / Chat / TTS / Embeddings |

---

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

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| API docs | http://localhost:8000/docs |
| Health | http://localhost:8000/api/health |

---

## Local development (no Docker)

### Backend

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

Use SQLite (simplest) by keeping the default in `.env`:

```env
DATABASE_URL=sqlite+aiosqlite:///./voiceagent.db
APP_ENV=development
```

Then:

```bash
cd backend
python scripts/bootstrap_db.py
python -m alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Optional: run Postgres + Redis only via Docker, then set:

```env
DATABASE_URL=postgresql+asyncpg://voiceagent:voiceagent@localhost:5432/voiceagent
REDIS_URL=redis://localhost:6379/0
```

```bash
docker compose up -d db redis
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: http://localhost:3000 · API: http://localhost:8000

### Tests

```bash
cd backend
pytest -q
```

---

## Environment variables

Copy [`.env.example`](.env.example) → `.env`. Important keys:

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | JWT signing secret |
| `ENCRYPTION_KEY` | Fernet material for stored API credentials |
| `DATABASE_URL` | Async SQLAlchemy URL |
| `REDIS_URL` | Redis connection (optional in development) |
| `OPENAI_API_KEY` | STT / LLM / TTS / embeddings |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins |

---

## How to use the product

1. Register at `/register` and sign in
2. Create an agent under **Agents** (prompt, personality, model, voice)
3. Upload knowledge documents and attach tools
4. Open **Playground** — speak or type; review transcript & latency
5. **Publish** the agent and share `/a/{slug}`
6. Review **Analytics** for sessions, latency, and history

---

## Architecture

```text
Browser (Next.js)
   │  REST + JWT
   │  HTTP multipart voice turns
   ▼
FastAPI
   ├── PostgreSQL  (agents, KB, transcripts, analytics)
   ├── Redis       (rate limits, session locks — optional locally)
   └── OpenAI      (Whisper / Chat / TTS / Embeddings)
```

Voice turn flow: **mic → VAD → STT → RAG → LLM (+ tools) → TTS → playback**, with confirmation for sensitive tools and local barge-in on the client.

More detail: [docs/architecture.md](docs/architecture.md)

---

## Repository layout

```text
├── backend/              # FastAPI app, Alembic, tests
├── frontend/             # Next.js studio + public agent pages
├── docs/
│   ├── demo/             # Narrated MP4 + frame generator
│   ├── screenshots/      # README preview images
│   ├── architecture.md
│   ├── rnd.md
│   ├── testing-eval.md
│   └── deployment.md
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Documentation

| Doc | Contents |
|-----|----------|
| [R&D document](docs/rnd.md) | Problem, competitors, design decisions |
| [Architecture](docs/architecture.md) | Components, voice sequence, routes |
| [Testing & evaluation](docs/testing-eval.md) | Tests and AI eval notes |
| [Demo video notes](docs/demo-video.md) | Storyboard and regenerate steps |
| [Deployment](docs/deployment.md) | Docker and production notes |

---

## Assignment compliance

| Requirement | Status |
|-------------|--------|
| Public repo named `StudentName-Q2` | `padmanaban-q2` |
| Agent CRUD + configuration | ✅ |
| STT / LLM / TTS voice loop | ✅ |
| Browser voice + VAD / barge-in | ✅ |
| Knowledge base + RAG | ✅ |
| Tools + sensitive confirmation | ✅ |
| Playground + publish `/a/{slug}` | ✅ |
| Analytics dashboard | ✅ |
| Auth + encrypted credentials | ✅ |
| Docker deployment | ✅ |
| Tests + R&D + demo video | ✅ |

---

## License

Assignment / educational use — Studio Lite LLP AI Intern Project.
