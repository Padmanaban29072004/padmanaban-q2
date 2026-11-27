"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, type Agent } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function AgentsPage() {
  const { token } = useAuth();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      setAgents(await api.listAgents(token));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load agents");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  return (
    <AppShell>
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Agents</h1>
          <p className="mt-1 text-[var(--muted)]">Create and configure voice agents.</p>
        </div>
        <Link href="/agents/new" className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm text-white">
          New agent
        </Link>
      </div>
      {loading && <p className="mt-6 text-[var(--muted)]">Loading agents…</p>}
      {error && (
        <div className="mt-6">
          <p className="text-rose-600">{error}</p>
          <button type="button" onClick={() => void load()} className="mt-3 rounded-lg border px-3 py-2 text-sm">
            Retry
          </button>
        </div>
      )}
      {!loading && !error && (
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        {agents.map((agent) => (
          <Link
            key={agent.id}
            href={`/agents/${agent.id}`}
            className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-5 transition hover:border-[var(--accent)]"
          >
            <div className="flex items-start justify-between gap-2">
              <h2 className="font-display text-lg">{agent.name}</h2>
              <span className="text-xs text-[var(--muted)]">{agent.llm_model}</span>
            </div>
            <p className="mt-2 line-clamp-2 text-sm text-[var(--muted)]">
              {agent.description || agent.personality || "No description"}
            </p>
            <div className="mt-4 flex gap-2 text-xs">
              <span className="rounded-md bg-[var(--panel-2)] px-2 py-1">{agent.tts_voice}</span>
              <span className="rounded-md bg-[var(--panel-2)] px-2 py-1">
                {agent.is_published ? "Published" : "Draft"}
              </span>
            </div>
          </Link>
        ))}
      </div>
      )}
    </AppShell>
  );
}
