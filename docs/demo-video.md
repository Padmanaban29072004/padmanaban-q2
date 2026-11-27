# Demo Video

## Deliverable

- **Video:** [`docs/demo/voxforge-demo.mp4`](demo/voxforge-demo.mp4) (~2 min narrated walkthrough)
- **Narration:** Microsoft Edge TTS (`en-US-JennyNeural`) muxed as AAC; scripts in `generate_demo_video.py` → `NARRATION`
- **Frames:** `docs/demo/frames/*.png`
- **Audio clips:** `docs/demo/audio/` + `docs/demo/narration.wav`
- **Screenshots:** `docs/screenshots/` (copied from key frames for README)
- **Generator:** `docs/demo/generate_demo_video.py` (requires `pip install pillow edge-tts` + ffmpeg)

## What the video covers

1. **Title** — VoxForge brand
2. **Landing** — hero + capabilities
3. **Auth** — register / login
4. **Dashboard** — agents + session metrics
5. **Create agent** — prompt, personality, model, voice
6. **Knowledge + tools** — RAG docs ready; calculator + confirmation tools
7. **Playground** — transcript, VAD listening, latency debug
8. **Tool confirmation** — approve sensitive `create_ticket`
9. **Publish** — public `/a/{slug}` page
10. **Analytics** — sessions, latency, conversation history
11. **Architecture** — Next.js, FastAPI, Postgres, Redis, OpenAI
12. **Outro**

## Regenerate

Requires Python + Pillow and `ffmpeg` on PATH (or the WinGet Gyan.FFmpeg path used in the script).

```bash
python docs/demo/generate_demo_video.py
```

## Live recording (optional)

For a longer narrated take with a running stack:

1. Landing + register/login (VoxForge brand)
2. Create agent — name, personality, system prompt, voice
3. Attach knowledge — upload a short document; show status `ready`
4. Attach tools — calculator + confirmation tool
5. Playground — push-to-talk and/or VAD; show transcript + spoken reply
6. Tool confirmation — trigger sensitive tool; approve
7. Publish — copy `/a/{slug}` and talk as an anonymous visitor
8. Analytics — show session counts and conversation history
9. Architecture mention — Docker, FastAPI, Next.js, OpenAI STT/LLM/TTS

### Capture tips

- Use a quiet room and headset mic
- Show API docs briefly (`/docs`) for engineering depth
- Keep on-screen latency numbers visible in the playground transcript
