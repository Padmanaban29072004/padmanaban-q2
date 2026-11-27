"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, type Agent, type AnalyticsSummary } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function DashboardPage() {
  const { token } = useAuth();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [stats, setStats] = useState<AnalyticsSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [a, s] = await Promise.all([api.listAgents(token), api.analytics(token)]);
      setAgents(a);
      setStats(s);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load dashboard");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  if (loading) {
    return <AppShell><p className="text-[var(--muted)]">Loading dashboard…</p></AppShell>;
  }

  if (error) {
    return (
      <AppShell>
        <p className="text-rose-600">{error}</p>
        <button type="button" onClick={() => void load()} className="mt-3 rounded-lg border px-3 py-2 text-sm">
          Retry
        </button>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="animate-rise">
        <h1 className="font-display text-3xl">Overview</h1>
        <p className="mt-1 text-[var(--muted)]">Manage agents, test voice, and track performance.</p>

        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Agents", agents.length],
            ["Sessions", stats?.total_sessions ?? 0],
            ["Messages", stats?.total_messages ?? 0],
            ["Avg latency", `${Math.round(stats?.avg_latency_ms ?? 0)} ms`],
          ].map(([label, value]) => (
            <div key={label as string} className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
              <p className="text-sm text-[var(--muted)]">{label}</p>
              <p className="mt-2 font-display text-2xl">{value}</p>
            </div>
          ))}
        </div>

        <div className="mt-8 flex items-center justify-between">
          <h2 className="font-display text-xl">Your agents</h2>
          <Link href="/agents/new" className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm text-white">
            New agent
          </Link>
        </div>
        <div className="mt-4 grid gap-3">
          {agents.length === 0 && (
            <p className="rounded-xl border border-dashed border-[var(--line)] p-8 text-center text-sm text-[var(--muted)]">
              No agents yet. Create your first voice agent to get started.
            </p>
          )}
          {agents.slice(0, 5).map((agent) => (
            <Link
              key={agent.id}
              href={`/agents/${agent.id}`}
              className="flex items-center justify-between rounded-xl border border-[var(--line)] bg-[var(--panel)] px-4 py-3 hover:border-[var(--accent)]"
            >
              <div>
                <p className="font-medium">{agent.name}</p>
                <p className="text-sm text-[var(--muted)]">{agent.description || "No description"}</p>
              </div>
              <span
                className={`rounded-full px-2 py-0.5 text-xs ${
                  agent.is_published
                    ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "bg-[var(--panel-2)] text-[var(--muted)]"
                }`}
              >
                {agent.is_published ? "Published" : "Draft"}
              </span>
            </Link>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
