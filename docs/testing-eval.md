# Testing & Evaluation Report

## Automated tests

Run from `backend/`:

```bash
pytest -q
```

Covered:

- Arithmetic tool safety (`safe_eval_arithmetic`)
- Builtin tool execution (`get_current_time`, `calculator`)
- Confirmation approve/cancel flow
- Text chunking boundaries
- Cosine similarity sanity

## Manual test plan (voice platform)

1. **Auth** — register, login, JWT-protected routes reject anonymous calls.
2. **Agent CRUD** — create, edit prompt/voice/model, delete.
3. **RAG** — upload a short TXT/PDF; ask a question only answerable from the doc.
4. **Tools** — attach calculator; ask “what is 17*19?”; attach `create_reminder` and verify confirmation UI.
5. **Playground** — push-to-talk produces transcript + spoken reply; latency shown.
6. **VAD** — enable VAD, speak a sentence, silence ends the turn.
7. **Barge-in** — start TTS, press Interrupt or speak; playback stops.
8. **Publish** — publish agent; open `/a/{slug}` without login; converse.
9. **Analytics** — sessions/messages increase; conversation history lists turns.
10. **Docker** — `docker compose up --build` serves FE + API health.

## AI performance evaluation (basic)

| Metric | Method | Target (dev) |
|--------|--------|--------------|
| Turn latency | `messages.latency_ms` / analytics avg | < 8s with gpt-4o-mini + whisper + tts |
| Empty STT rate | Count empty transcripts | < 10% in quiet room |
| Tool success | Confirm + calculator correctness | 100% on scripted prompts |
| RAG usefulness | Ask KB-only fact | Correct answer when doc ready |
| Interrupt responsiveness | Time to stop audio | Immediate client-side |

### Sample eval script (manual)

1. Create agent “Campus Guide” with prompt focused on short answers.
2. Upload a FAQ document containing “Library closes at 9 PM”.
3. Ask by voice: “When does the library close?”
4. Expect reply mentioning 9 PM; note latency.
5. Ask “Remind me to email the dean tomorrow” with reminder tool attached → confirm → spoken acknowledgement.

## Known limitations

- STT is utterance-based (VAD segments), not fully token-streaming realtime.
- Embeddings stored as JSON for portability; large corpora should migrate to pgvector.
- Public pages use server env OpenAI key (not per-visitor keys).
- Demo quality depends on microphone and `OPENAI_API_KEY` quota.
