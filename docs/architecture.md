# Architecture

## Overview

VoxForge is a modular full-stack platform:

- **frontend/** — Next.js App Router UI (studio + public agent pages)
- **backend/** — FastAPI orchestration API and voice pipeline
- **PostgreSQL** — persistent agents, KB, transcripts, analytics
- **Redis** — shared rate limits, session locks, and cache (optional local fallback)
- **OpenAI** — STT, LLM, TTS, embeddings

## Component diagram

```mermaid
flowchart LR
  User[Browser_User] --> FE[Next.js_VoxForge]
  FE -->|REST_JWT| API[FastAPI]
  FE -->|HTTP_Multipart| API
  FE -->|Mic_VAD| FE
  API --> PG[(PostgreSQL)]
  API --> Redis[(Redis)]
  API --> OAI[OpenAI_APIs]
```

## Voice turn sequence

```mermaid
sequenceDiagram
  participant U as User
  participant FE as Frontend
  participant API as VoiceOrchestrator
  participant STT as Whisper
  participant RAG as RAG
  participant LLM as LLM
  participant Tools as Tools
  participant TTS as TTS

  U->>FE: Speak
  FE->>FE: VAD segments utterance
  FE->>API: HTTP multipart audio webm
  API->>STT: transcribe
  STT-->>API: text
  API->>RAG: retrieve chunks
  RAG-->>API: context
  API->>LLM: chat + tools
  alt needs confirmation
    LLM-->>API: tool call sensitive
    API-->>FE: confirmation prompt
    U->>FE: approve/cancel
    FE->>API: confirm
  else normal / safe tool
    API->>Tools: execute
    Tools-->>API: result
    API->>LLM: continue
  end
  LLM-->>API: reply text
  API->>TTS: synthesize
  TTS-->>API: mp3
  API-->>FE: transcript + audio + latency
  FE->>U: play audio
```

The browser playground uses the HTTP multipart path so provider work can be bounded
and errors can be returned per turn. There is no server-side interruption channel;
the browser stops local TTS playback when the user barges in.

## Backend modules

| Path | Role |
|------|------|
| `app/api/*` | HTTP/WS routers |
| `app/services/voice.py` | Turn orchestration |
| `app/services/stt.py` / `tts.py` / `llm.py` | Provider adapters |
| `app/services/rag.py` | Extract, chunk, embed, retrieve |
| `app/services/tools.py` | Builtin tools + confirmation store |
| `app/services/analytics.py` | Event logging + summary |
| `app/core/security.py` | JWT, password, encryption |

## Frontend routes

| Route | Purpose |
|-------|---------|
| `/` | Landing |
| `/login`, `/register` | Auth |
| `/dashboard` | Overview |
| `/agents`, `/agents/new`, `/agents/[id]` | Agent lifecycle |
| `/agents/[id]/playground` | Voice test harness |
| `/a/[slug]` | Published public agent |
| `/analytics` | Monitoring |
| `/settings` | Credentials |

## Deployment

`docker compose up --build` runs `db`, `redis`, `backend`, `frontend` and applies
Alembic migrations before starting the API.

Documents are stored in the database as bounded blobs so they do not depend on an
ephemeral application filesystem. Database data persists in `pgdata`.
