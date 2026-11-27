"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function NewAgentPage() {
  const { token } = useAuth();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: "",
    description: "",
    personality: "",
    system_prompt: "You are a helpful, concise voice assistant.",
    llm_provider: "openai",
    llm_model: "gpt-4o-mini",
    temperature: 0.7,
    tts_voice: "alloy",
  });

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const agent = await api.createAgent(token, form);
      router.push(`/agents/${agent.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create agent");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <h1 className="font-display text-3xl">New agent</h1>
      <form onSubmit={onSubmit} className="mt-6 max-w-2xl space-y-4 rounded-xl border border-[var(--line)] bg-[var(--panel)] p-5">
        {(
          [
            ["name", "Name", "text"],
            ["description", "Description", "text"],
            ["personality", "Personality", "text"],
            ["system_prompt", "System prompt", "textarea"],
            ["llm_model", "LLM model", "text"],
            ["tts_voice", "TTS voice", "text"],
          ] as const
        ).map(([key, label, type]) => (
          <label key={key} className="block text-sm">
            {label}
            {type === "textarea" ? (
              <textarea
                required={key === "system_prompt"}
                rows={4}
                value={form[key] as string}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
              />
            ) : (
              <input
                required={key === "name"}
                value={form[key] as string}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
              />
            )}
          </label>
        ))}
        <label className="block text-sm">
          Temperature
          <input
            type="number"
            min={0}
            max={2}
            step={0.1}
            value={form.temperature}
            onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })}
            className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
          />
        </label>
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm text-white disabled:opacity-50"
        >
          {busy ? "Creating…" : "Create agent"}
        </button>
      </form>
    </AppShell>
  );
}
