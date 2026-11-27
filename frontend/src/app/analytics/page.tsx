"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, type AnalyticsSummary, type Conversation } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function AnalyticsPage() {
  const { token } = useAuth();
  const [stats, setStats] = useState<AnalyticsSummary | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [s, c] = await Promise.all([api.analytics(token), api.listConversations(token)]);
      setStats(s);
      setConversations(c);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load analytics");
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
      <h1 className="font-display text-3xl">Analytics</h1>
      <p className="mt-1 text-[var(--muted)]">Sessions, latency, errors, and conversation history.</p>
      {loading && <p className="mt-6 text-[var(--muted)]">Loading analytics…</p>}
      {error && (
        <div className="mt-6">
          <p className="text-rose-600">{error}</p>
          <button type="button" onClick={() => void load()} className="mt-3 rounded-lg border px-3 py-2 text-sm">
            Retry
          </button>
        </div>
      )}

      {!loading && !error && <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Total sessions", stats?.total_sessions ?? 0],
          ["Total messages", stats?.total_messages ?? 0],
          ["Avg latency", `${Math.round(stats?.avg_latency_ms ?? 0)} ms`],
          ["Errors", stats?.error_count ?? 0],
        ].map(([label, value]) => (
          <div key={label as string} className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
            <p className="text-sm text-[var(--muted)]">{label}</p>
            <p className="mt-2 font-display text-2xl">{value}</p>
          </div>
        ))}
      </div>}

      {!loading && !error && <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
          <h2 className="font-display text-lg">Sessions by day</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {(stats?.sessions_by_day || []).length === 0 && (
              <li className="text-[var(--muted)]">No session data yet.</li>
            )}
            {stats?.sessions_by_day.map((row) => (
              <li key={row.date} className="flex justify-between rounded-lg bg-[var(--panel-2)] px-3 py-2">
                <span>{row.date}</span>
                <span>{row.count}</span>
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
          <h2 className="font-display text-lg">Top agents</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {(stats?.top_agents || []).length === 0 && (
              <li className="text-[var(--muted)]">No agents yet.</li>
            )}
            {stats?.top_agents.map((row) => (
              <li key={row.agent_id} className="flex justify-between rounded-lg bg-[var(--panel-2)] px-3 py-2">
                <span>{row.name}</span>
                <span>{row.sessions} sessions</span>
              </li>
            ))}
          </ul>
        </section>
      </div>}

      {!loading && !error && <section className="mt-8 rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
        <h2 className="font-display text-lg">Recent conversations</h2>
        <div className="mt-3 space-y-3">
          {conversations.length === 0 && (
            <p className="text-sm text-[var(--muted)]">No conversations recorded.</p>
          )}
          {conversations.slice(0, 10).map((c) => (
            <details key={c.id} className="rounded-lg bg-[var(--panel-2)] p-3 text-sm">
              <summary className="cursor-pointer font-medium">
                #{c.id} · agent {c.agent_id} · {c.source} · {c.messages?.length || 0} messages
              </summary>
              <ul className="mt-2 space-y-1 text-[var(--muted)]">
                {(c.messages || []).slice(-8).map((m) => (
                  <li key={m.id}>
                    <strong>{m.role}:</strong> {m.content.slice(0, 200)}
                    {m.latency_ms != null ? ` (${Math.round(m.latency_ms)} ms)` : ""}
                  </li>
                ))}
              </ul>
            </details>
          ))}
        </div>
      </section>}
    </AppShell>
  );
}
