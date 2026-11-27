"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { VoicePlayground } from "@/components/VoicePlayground";
import { api } from "@/lib/api";

type PublicAgent = {
  id: number;
  name: string;
  description: string;
  personality: string;
  tts_voice: string;
  public_slug: string | null;
  is_available: boolean;
};

export default function PublicAgentPage() {
  const params = useParams();
  const slug = String(params.slug || "");
  const [agent, setAgent] = useState<PublicAgent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!slug) return;
    api
      .getPublicAgent(slug)
      .then(setAgent)
      .catch((e) => setError(e instanceof Error ? e.message : "Not found"))
      .finally(() => setLoading(false));
  }, [slug]);

  return (
    <div className="relative min-h-screen">
      <div className="atmosphere" />
      <main className="relative z-10 mx-auto max-w-6xl px-4 py-8">
        <p className="font-display text-sm text-[var(--accent)]">VoxForge</p>
        {loading && <p className="mt-6 text-[var(--muted)]">Loading agent…</p>}
        {error && <p className="mt-6 text-rose-600">{error}</p>}
        {agent && (
          <>
            <h1 className="mt-2 font-display text-4xl">{agent.name}</h1>
            <p className="mt-2 max-w-2xl text-[var(--muted)]">
              {agent.description || agent.personality || "Talk with this published voice agent."}
            </p>
            <div className="mt-8">
              <VoicePlayground
                agentId={agent.id}
                publicSlug={slug}
                mode="public"
              />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
