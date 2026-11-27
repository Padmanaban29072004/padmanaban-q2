"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, type Agent, type AgentTool, type DocumentItem, type ToolItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function AgentDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const { token } = useAuth();
  const router = useRouter();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [agentTools, setAgentTools] = useState<AgentTool[]>([]);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    if (!token || !id) return;
    setLoading(true);
    setError(null);
    try {
      const [a, d, t, at] = await Promise.all([
        api.getAgent(token, id),
        api.listDocuments(token, id),
        api.listTools(token),
        api.listAgentTools(token, id),
      ]);
      setAgent(a);
      setDocs(d);
      setTools(t);
      setAgentTools(at);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load agent");
    } finally {
      setLoading(false);
    }
  }, [token, id]);

  useEffect(() => {
    const timer = window.setTimeout(() => void reload(), 0);
    return () => window.clearTimeout(timer);
  }, [reload]);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!token || !agent) return;
    setSaving(true);
    setMessage(null);
    try {
      const updated = await api.updateAgent(token, agent.id, {
        name: agent.name,
        description: agent.description,
        personality: agent.personality,
        system_prompt: agent.system_prompt,
        llm_provider: agent.llm_provider,
        llm_model: agent.llm_model,
        temperature: agent.temperature,
        tts_voice: agent.tts_voice,
        tts_model: agent.tts_model,
        stt_model: agent.stt_model,
        is_available: agent.is_available,
      });
      setAgent(updated);
      setMessage("Saved");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <AppShell>
        <p className="text-[var(--muted)]">Loading agent…</p>
      </AppShell>
    );
  }
  if (!agent || error) {
    return (
      <AppShell>
        <p className="text-rose-600">{error || "Agent not found"}</p>
        <button type="button" onClick={() => void reload()} className="mt-3 rounded-lg border px-3 py-2 text-sm">
          Retry
        </button>
      </AppShell>
    );
  }

  const attachedIds = new Set(agentTools.map((t) => t.tool_id));

  return (
    <AppShell>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{agent.name}</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {agent.is_published
              ? `Published at /a/${agent.public_slug}`
              : "Draft — publish when ready"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`/agents/${agent.id}/playground`}
            className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm text-white"
          >
            Open playground
          </Link>
          <button
            type="button"
            onClick={async () => {
              if (!token) return;
              const updated = agent.is_published
                ? await api.unpublishAgent(token, agent.id)
                : await api.publishAgent(token, agent.id);
              setAgent(updated);
            }}
            className="rounded-lg border border-[var(--line)] px-4 py-2 text-sm"
          >
            {agent.is_published ? "Unpublish" : "Publish"}
          </button>
          <button
            type="button"
            onClick={async () => {
              if (!token || !confirm("Delete this agent?")) return;
              await api.deleteAgent(token, agent.id);
              router.push("/agents");
            }}
            className="rounded-lg border border-rose-300 px-4 py-2 text-sm text-rose-700"
          >
            Delete
          </button>
        </div>
      </div>

      <form onSubmit={save} className="mt-6 grid gap-4 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
          <h2 className="font-display text-lg">Configuration</h2>
          {(
            [
              ["name", "Name"],
              ["description", "Description"],
              ["personality", "Personality"],
              ["llm_model", "LLM model"],
              ["tts_voice", "TTS voice"],
              ["stt_model", "STT model"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="block text-sm">
              {label}
              <input
                value={String(agent[key] ?? "")}
                onChange={(e) => setAgent({ ...agent, [key]: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
              />
            </label>
          ))}
          <label className="block text-sm">
            System prompt
            <textarea
              rows={5}
              value={agent.system_prompt}
              onChange={(e) => setAgent({ ...agent, system_prompt: e.target.value })}
              className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
            />
          </label>
          <label className="block text-sm">
            Temperature
            <input
              type="number"
              min={0}
              max={2}
              step={0.1}
              value={agent.temperature}
              onChange={(e) => setAgent({ ...agent, temperature: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
            />
          </label>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--ink)] px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save changes"}
          </button>
          {message && <p className="text-sm text-[var(--muted)]">{message}</p>}
        </section>

        <div className="space-y-4">
          <section className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
            <h2 className="font-display text-lg">Knowledge base</h2>
            <p className="mt-1 text-sm text-[var(--muted)]">Upload PDF, DOCX, or TXT for RAG.</p>
            <input
              type="file"
              accept=".pdf,.txt,.md,.docx,.csv"
              className="mt-3 block w-full text-sm"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file || !token) return;
                try {
                  await api.uploadDocument(token, agent.id, file);
                  await reload();
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Upload failed");
                }
              }}
            />
            <ul className="mt-3 space-y-2">
              {docs.map((doc) => (
                <li
                  key={doc.id}
                  className="flex items-center justify-between rounded-lg bg-[var(--panel-2)] px-3 py-2 text-sm"
                >
                  <span>
                    {doc.filename}{" "}
                    <span className="text-[var(--muted)]">({doc.status})</span>
                  </span>
                  <button
                    type="button"
                    className="text-rose-600"
                    onClick={async () => {
                      if (!token) return;
                      await api.deleteDocument(token, agent.id, doc.id);
                      await reload();
                    }}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
            <h2 className="font-display text-lg">Tools</h2>
            <ul className="mt-3 space-y-2">
              {tools.map((tool) => {
                const attached = agentTools.find((at) => at.tool_id === tool.id);
                return (
                  <li
                    key={tool.id}
                    className="flex items-start justify-between gap-2 rounded-lg bg-[var(--panel-2)] px-3 py-2 text-sm"
                  >
                    <div>
                      <p className="font-medium">{tool.display_name}</p>
                      <p className="text-[var(--muted)]">{tool.description}</p>
                      {tool.requires_confirmation && (
                        <p className="mt-1 text-xs text-amber-700">Requires confirmation</p>
                      )}
                    </div>
                    {attached ? (
                      <button
                        type="button"
                        className="shrink-0 text-rose-600"
                        onClick={async () => {
                          if (!token) return;
                          await api.detachTool(token, agent.id, attached.id);
                          await reload();
                        }}
                      >
                        Detach
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="shrink-0 text-[var(--accent)]"
                        onClick={async () => {
                          if (!token) return;
                          await api.attachTool(token, agent.id, tool.id);
                          await reload();
                        }}
                      >
                        Attach
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
            {attachedIds.size === 0 && (
              <p className="mt-2 text-xs text-[var(--muted)]">No tools attached yet.</p>
            )}
          </section>
        </div>
      </form>
    </AppShell>
  );
}
