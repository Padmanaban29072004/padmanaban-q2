"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type TurnResult } from "@/lib/api";
import { playBase64Audio, SimpleVadRecorder } from "@/lib/vad";

type TranscriptItem = {
  role: "user" | "assistant" | "system";
  content: string;
  latency_ms?: number;
};

type Props = {
  agentId: number;
  token?: string | null;
  publicSlug?: string;
  mode?: "playground" | "public";
};

export function VoicePlayground({ agentId, token, publicSlug, mode = "playground" }: Props) {
  const [sessionId, setSessionId] = useState(
    () => (mode === "public" || !token ? globalThis.crypto?.randomUUID?.() || "" : "")
  );
  const [sessionReady, setSessionReady] = useState(mode === "public");
  const [items, setItems] = useState<TranscriptItem[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [vadOn, setVadOn] = useState(false);
  const [status, setStatus] = useState("Idle");
  const [error, setError] = useState<string | null>(null);
  const [pendingConfirm, setPendingConfirm] = useState<TurnResult["confirmation"]>(null);
  const isSessionReady =
    mode === "public" ? Boolean(sessionId) : Boolean(token && sessionReady && sessionId);
  const displayStatus =
    mode === "playground" && token && !sessionReady && !error ? "Preparing session…" : status;
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const vadRef = useRef<SimpleVadRecorder | null>(null);
  const recordingRef = useRef(false);

  useEffect(() => {
    if (!token || mode === "public") {
      return;
    }
    let cancelled = false;
    api.createVoiceSession(token)
      .then((r) => {
        if (!cancelled) {
          setSessionId(r.session_id);
          setSessionReady(true);
          setStatus("Idle");
        }
      })
      .catch(() => {
        if (!cancelled) {
          setError("Unable to create a voice session. Retry the page.");
          setStatus("Error");
        }
      });
    return () => {
      cancelled = true;
      setSessionReady(false);
    };
  }, [mode, token]);

  const applyResult = useCallback((result: TurnResult) => {
    if (result.transcript_user) {
      setItems((prev) => [...prev, { role: "user", content: result.transcript_user }]);
    }
    setItems((prev) => [
      ...prev,
      { role: "assistant", content: result.reply_text, latency_ms: result.latency_ms },
    ]);
    if (result.audio_base64) {
      audioRef.current?.pause();
      audioRef.current = playBase64Audio(
        result.audio_base64,
        result.audio_format || "mp3",
        () => {
          setError("Audio playback was blocked. Use the browser's media controls to retry.");
        }
      );
    }
    if (result.needs_confirmation && result.confirmation) {
      setPendingConfirm(result.confirmation);
      setStatus("Awaiting confirmation");
    } else {
      setPendingConfirm(null);
      setStatus("Idle");
    }
  }, []);

  const sendAudio = useCallback(
    async (blob: Blob) => {
      if (!isSessionReady || !sessionId || busy) return;
      setBusy(true);
      setError(null);
      setStatus("Thinking…");
      try {
        // Barge-in: stop current playback
        audioRef.current?.pause();
        let result: TurnResult;
        if (mode === "public" && publicSlug) {
          result = await api.publicVoiceTurn(publicSlug, sessionId, { audio: blob });
        } else {
          if (!token) throw new Error("Not authenticated");
          result = await api.voiceTurn(token, agentId, sessionId, { audio: blob, source: "playground" });
        }
        applyResult(result);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Voice turn failed");
        setStatus("Error");
      } finally {
        setBusy(false);
      }
    },
    [agentId, applyResult, busy, isSessionReady, mode, publicSlug, sessionId, token]
  );

  const sendText = async () => {
    if (!isSessionReady || !text.trim() || !sessionId) return;
    setBusy(true);
    setError(null);
    setStatus("Thinking…");
    try {
      audioRef.current?.pause();
      let result: TurnResult;
      if (mode === "public" && publicSlug) {
        result = await api.publicVoiceTurn(publicSlug, sessionId, { text });
      } else {
        if (!token) throw new Error("Not authenticated");
        result = await api.voiceTurn(token, agentId, sessionId, { text, source: "playground" });
      }
      setText("");
      applyResult(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Text turn failed");
      setStatus("Error");
    } finally {
      setBusy(false);
    }
  };

  const confirmAction = async (approved: boolean) => {
    if (!pendingConfirm || !token || !sessionId) return;
    setBusy(true);
    try {
      const result = await api.voiceConfirm(
        token,
        agentId,
        sessionId,
        pendingConfirm.confirmation_id,
        approved
      );
      applyResult(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Confirmation failed");
    } finally {
      setBusy(false);
    }
  };

  const togglePushToTalk = async () => {
    if (recordingRef.current) {
      vadRef.current?.stopManual();
      recordingRef.current = false;
      setListening(false);
      setStatus("Processing…");
      return;
    }
    const recorder = new SimpleVadRecorder({
      onSpeechEnd: (blob) => {
        void sendAudio(blob);
      },
    });
    vadRef.current = recorder;
    try {
      await recorder.startManual();
      recordingRef.current = true;
      setListening(true);
      setStatus("Listening…");
      audioRef.current?.pause();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Microphone permission failed");
      setStatus("Error");
      vadRef.current = null;
    }
  };

  const toggleVad = async () => {
    if (vadOn) {
      vadRef.current?.stop();
      vadRef.current = null;
      setVadOn(false);
      setListening(false);
      setStatus("Idle");
      return;
    }
    const recorder = new SimpleVadRecorder({
      onSpeechStart: () => {
        setListening(true);
        setStatus("Listening…");
        audioRef.current?.pause(); // barge-in / interrupt
      },
      onSpeechEnd: (blob) => {
        setListening(false);
        void sendAudio(blob);
      },
    });
    vadRef.current = recorder;
    try {
      await recorder.start();
      setVadOn(true);
      setStatus("VAD active — speak naturally");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Microphone permission failed");
      setStatus("Error");
      vadRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      vadRef.current?.stop();
      audioRef.current?.pause();
    };
  }, []);

  return (
    <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
      <section className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="font-display text-lg">Live transcript</h2>
          <span role="status" aria-live="polite" className="text-xs text-[var(--muted)]">
            {displayStatus}
          </span>
        </div>
        <div
          aria-live="polite"
          className="h-[420px] space-y-3 overflow-y-auto rounded-lg bg-[var(--panel-2)] p-3"
        >
          {items.length === 0 && (
            <p className="text-sm text-[var(--muted)]">
              Start speaking or type a message to test this agent.
            </p>
          )}
          {items.map((item, idx) => (
            <div
              key={`${idx}-${item.role}`}
              className={`max-w-[90%] rounded-lg px-3 py-2 text-sm ${
                item.role === "user"
                  ? "ml-auto bg-[var(--accent)] text-white"
                  : "bg-[var(--panel)] text-[var(--ink)]"
              }`}
            >
              <p>{item.content}</p>
              {item.latency_ms != null && (
                <p className="mt-1 text-[10px] opacity-70">{Math.round(item.latency_ms)} ms</p>
              )}
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-4">
        <div className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
          <h2 className="font-display text-lg">Voice controls</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Push-to-talk or continuous VAD with barge-in (interrupts TTS when you speak).
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!isSessionReady || busy || vadOn}
              onClick={() => void togglePushToTalk()}
              className={`rounded-lg px-4 py-2 text-sm font-medium text-white ${
                listening ? "bg-rose-600" : "bg-[var(--accent)] hover:opacity-90"
              } disabled:opacity-50`}
            >
              {listening ? "Stop & send" : "Start talking"}
            </button>
            <button
              type="button"
              disabled={!isSessionReady || busy}
              onClick={() => void toggleVad()}
              className="rounded-lg border border-[var(--line)] px-4 py-2 text-sm hover:bg-[var(--panel-2)] disabled:opacity-50"
            >
              {vadOn ? "Stop VAD" : "Enable VAD"}
            </button>
            <button
              type="button"
              onClick={() => {
                audioRef.current?.pause();
                setStatus("Interrupted");
              }}
              className="rounded-lg border border-[var(--line)] px-4 py-2 text-sm hover:bg-[var(--panel-2)]"
            >
              Interrupt TTS
            </button>
          </div>
          {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}
        </div>

        <div className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
          <h2 className="font-display text-lg">Text fallback</h2>
          <div className="mt-3 flex gap-2">
            <input
              aria-label="Message"
              disabled={!isSessionReady}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void sendText()}
              placeholder="Type a message…"
              className="flex-1 rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="button"
              disabled={!isSessionReady || busy || !text.trim()}
              onClick={() => void sendText()}
              className="rounded-lg bg-[var(--ink)] px-4 py-2 text-sm text-white disabled:opacity-50"
            >
              Send
            </button>
          </div>
        </div>

        {pendingConfirm && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4">
            <h3 className="font-medium text-amber-900">Confirm action</h3>
            <p className="mt-1 text-sm text-amber-800">{pendingConfirm.message}</p>
            <pre className="mt-2 overflow-auto rounded bg-white/70 p-2 text-xs">
              {JSON.stringify(pendingConfirm.arguments, null, 2)}
            </pre>
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                disabled={busy || !token}
                onClick={() => void confirmAction(true)}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm text-white disabled:opacity-50"
              >
                Approve
              </button>
              <button
                type="button"
                disabled={busy || !token}
                onClick={() => void confirmAction(false)}
                className="rounded-lg border border-amber-400 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                Cancel
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
