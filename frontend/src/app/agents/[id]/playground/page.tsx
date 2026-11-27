"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { VoicePlayground } from "@/components/VoicePlayground";
import { api, type Agent } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function PlaygroundPage() {
  const params = useParams();
  const id = Number(params.id);
  const { token } = useAuth();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !id) return;
    const timer = window.setTimeout(() => {
      setLoading(true);
      void api
        .getAgent(token, id)
        .then(setAgent)
        .catch((e) => setError(e instanceof Error ? e.message : "Could not load agent"))
        .finally(() => setLoading(false));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [token, id]);

  return (
    <AppShell>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm text-[var(--muted)]">
            <Link href={`/agents/${id}`} className="hover:text-[var(--accent)]">
              ← Back to agent
            </Link>
          </p>
          <h1 className="font-display text-3xl">Playground — {agent?.name || "…"}</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Test voice interaction, transcripts, tools, and RAG before publishing.
          </p>
        </div>
      </div>
      {loading && <p className="text-[var(--muted)]">Loading agent…</p>}
      {error && (
        <div>
          <p className="text-rose-600">{error}</p>
          <button type="button" onClick={() => window.location.reload()} className="mt-3 rounded-lg border px-3 py-2 text-sm">
            Retry
          </button>
        </div>
      )}
      {!loading && !error && token && agent && (
        <VoicePlayground agentId={agent.id} token={token} mode="playground" />
      )}
    </AppShell>
  );
}
