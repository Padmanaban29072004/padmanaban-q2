# R&D Documentation — AI Voice Agent Development Platform

## 1. Problem statement and project objectives

Users need a single application to **create, configure, test, deploy, and manage** multiple AI voice agents that can:

- Listen (speech-to-text)
- Understand with conversational context (LLM)
- Ground answers in private knowledge (RAG)
- Take actions (tools / function calling)
- Speak naturally (text-to-speech)
- Interact in real time through the browser (VAD, turn-taking, barge-in)

**Objective:** Ship a complete working platform (not a thin UI over a hosted voice-agent SaaS), with Docker deployment, auth, analytics, and documentation.

## 2. Existing platforms and competitor analysis

| Platform | Strengths | Gaps vs this assignment |
|----------|-----------|-------------------------|
| Dograh | Voice agent builder UX | Closed product; not a student-owned stack |
| Retell / Vapi | Telephony + low latency | Telephony-first; less “own the platform” |
| Bland.ai | Phone agents | Not browser-first |
| OpenAI Realtime API | Excellent latency | Still need agent mgmt, RAG, deploy UI |
| Voiceflow | Conversation design | Broader chatbot focus |

**Positioning:** Browser-first voice studio with full ownership of orchestration (STT → LLM+RAG+tools → TTS), agent lifecycle, and analytics.

## 3. Technical research (STT, TTS, LLMs, realtime)

### Speech-to-Text
- **Whisper / OpenAI transcription** — strong multilingual accuracy; batch-friendly.
- Streaming STT (Realtime / WebSocket providers) reduces perceived latency further.
- **Choice:** Whisper via uploaded/chunked WebM blobs for reliability and simplicity; VAD segments utterances client-side.

### Text-to-Speech
- OpenAI TTS (`tts-1`, voices like `alloy`) — simple, good quality.
- ElevenLabs — more natural, optional upgrade via credentials module.

### LLMs
- GPT-4o-mini for cost/latency balance; configurable model string per agent.
- Context window managed by truncating recent conversation history server-side.

### Real-time communication
- HTTP multipart turns with client-side VAD; server-side WebSockets are intentionally
  out of scope until cancellable turn processing is implemented.
- **HTTP multipart** for audio turns (robust through proxies).
- WebRTC is a future stretch for lower audio latency peer media paths.

### Voice activity & turn-taking
- Client energy-based VAD (RMS threshold + silence hangover).
- Barge-in: pause/stop TTS playback when speech starts or user hits Interrupt.

## 4. System architecture and component design

See [architecture.md](architecture.md).

High-level:

```
Browser (Next.js) → FastAPI → OpenAI (STT/LLM/TTS/Embeddings)
                     ↓
              PostgreSQL + Redis
```

Voice turn orchestrator: authenticate → STT → RAG retrieve → LLM (± tools/confirm) → TTS → analytics.

## 5. Database schema and API architecture

### Core tables
- `users`, `agents`, `documents`, `document_chunks`
- `tools`, `agent_tools`
- `conversations`, `messages`
- `analytics_events`, `credentials`

### API surface (prefix `/api`)
- Auth: `/auth/register`, `/auth/login`, `/auth/me`
- Agents: CRUD, `/publish`, `/unpublish`, `/public/{slug}`
- Documents: upload/list/delete under `/agents/{id}/documents`
- Tools: catalog + attach/detach + confirm
- Voice: `/voice/session`, `/voice/agents/{id}/turn`, and public turn
- Conversations + `/analytics/summary`
- Encrypted `/credentials`

## 6. AI model and provider selection (justification)

| Concern | Choice | Why |
|---------|--------|-----|
| LLM | OpenAI GPT-4o-mini | Tool calling quality, speed, cost |
| STT | whisper-1 | Accuracy for varied accents |
| TTS | tts-1 / alloy | Low integration friction |
| Embeddings | text-embedding-3-small | Solid RAG quality at low cost |

Gemini / ElevenLabs are supported as stored credentials for future provider switching without redesigning the agent model.

## 7. Implementation approach and challenges

**Approach:** Modular FastAPI services (`stt`, `tts`, `llm`, `rag`, `tools`, `voice`) + Next.js studio UI.

**Challenges solved:**
- Browser mic codecs → WebM/Opus to Whisper
- Sensitive tools → confirmation gate before execution
- RAG without mandatory pgvector extension → JSON embeddings + cosine similarity (portable; swap to pgvector later)
- Latency → keep replies speech-friendly; log `latency_ms` per turn
- Double-commit / session ownership across HTTP and WebSocket paths

## 8. Testing methodology and AI performance evaluation

See [testing-eval.md](testing-eval.md).

- Unit tests for tools, chunking, similarity
- Manual voice playground eval checklist
- Metrics: turn latency, STT empty rate, tool confirmation success, RAG citation usefulness

## 9. Security, scalability, and optimization

- JWT auth; passwords hashed with bcrypt
- Provider keys encrypted (Fernet) or env-only — never sent to the browser
- CORS allowlist; Docker network isolation for DB/Redis
- Horizontal scale path: stateless API + Redis session hints + object storage for uploads
- Optimization: truncate history, batch embeddings, stream TTS in future iterations

## 10. Future improvements

- OpenAI Realtime / WebRTC media path for sub-second voice
- pgvector ANN search at scale
- Multi-tenant orgs and RBAC
- Telephony (Twilio) — optional per assignment
- Offline eval harness with golden conversations
- Multi-provider LLM router with fallbacks
