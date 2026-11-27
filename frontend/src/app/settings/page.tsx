"use client";

import { FormEvent, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { token, user } = useAuth();
  const [provider, setProvider] = useState("openai");
  const [label, setLabel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [creds, setCreds] = useState<
    { id: number; provider: string; label: string; created_at: string; masked_key: string }[]
  >([]);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    const timer = window.setTimeout(() => {
      setLoading(true);
      void api
        .listCredentials(token)
        .then(setCreds)
        .catch((e) => setError(e instanceof Error ? e.message : "Could not load credentials"))
        .finally(() => setLoading(false));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [token]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setMessage(null);
    try {
      await api.createCredential(token, { provider, label, api_key: apiKey });
      setApiKey("");
      setLabel("");
      setCreds(await api.listCredentials(token));
      setMessage("Credential stored encrypted on the server.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save credential");
    }
  }

  return (
    <AppShell>
      <h1 className="font-display text-3xl">Settings</h1>
      <p className="mt-1 text-[var(--muted)]">Account and provider credential management.</p>

      <section className="mt-6 max-w-xl rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
        <h2 className="font-display text-lg">Account</h2>
        <p className="mt-2 text-sm">Name: {user?.full_name || "—"}</p>
        <p className="text-sm">Email: {user?.email}</p>
      </section>

      <section className="mt-4 max-w-xl rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4">
        <h2 className="font-display text-lg">API credentials</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Keys are encrypted at rest. The platform also reads <code>OPENAI_API_KEY</code> from
          server environment when no stored OpenAI key is configured.
        </p>
        {loading && <p className="mt-3 text-sm text-[var(--muted)]">Loading credentials…</p>}
        {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}
        <form onSubmit={onSubmit} className="mt-4 space-y-3">
          <label className="block text-sm">
            Provider
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
            >
              <option value="openai">OpenAI</option>
            </select>
          </label>
          <label className="block text-sm">
            Label
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
            />
          </label>
          <label className="block text-sm">
            API key
            <input
              type="password"
              required
              minLength={8}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2"
            />
          </label>
          <button type="submit" className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm text-white">
            Save credential
          </button>
          {message && <p className="text-sm text-[var(--muted)]">{message}</p>}
        </form>
        <ul className="mt-4 space-y-2 text-sm">
          {creds.map((c) => (
            <li key={c.id} className="rounded-lg bg-[var(--panel-2)] px-3 py-2">
              {c.provider} · {c.label || "default"} · {c.masked_key}
            </li>
          ))}
        </ul>
      </section>
    </AppShell>
  );
}
