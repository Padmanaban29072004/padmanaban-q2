"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";

export default function HomePage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [loading, user, router]);

  return (
    <div className="relative min-h-screen overflow-hidden text-[var(--ink)]">
      <div className="atmosphere" />
      <div className="relative z-10 mx-auto flex min-h-screen max-w-5xl flex-col px-6 py-8">
        <header className="flex items-center justify-between">
          <p className="font-display text-2xl text-[var(--accent)] animate-rise">VoxForge</p>
          <div className="flex gap-2">
            <Link
              href="/login"
              className="rounded-lg px-4 py-2 text-sm text-[var(--muted)] hover:text-[var(--ink)]"
            >
              Log in
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white"
            >
              Get started
            </Link>
          </div>
        </header>

        <section className="mt-24 max-w-2xl animate-rise" style={{ animationDelay: "80ms" }}>
          <h1 className="font-display text-5xl leading-tight tracking-tight sm:text-6xl">
            Build voice agents that listen, think, and speak.
          </h1>
          <p className="mt-5 max-w-xl text-lg text-[var(--muted)]">
            Create, configure, test, and deploy browser-based AI voice agents with knowledge bases,
            tools, and real-time conversation — in one platform.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              href="/register"
              className="rounded-lg bg-[var(--ink)] px-5 py-3 text-sm font-medium text-white"
            >
              Launch studio
            </Link>
            <a
              href="#capabilities"
              className="rounded-lg border border-[var(--line)] bg-white/70 px-5 py-3 text-sm"
            >
              See capabilities
            </a>
          </div>
        </section>

        <section id="capabilities" className="mt-auto grid gap-4 py-16 sm:grid-cols-3">
          {[
            ["Real-time voice", "STT, TTS, VAD, and barge-in in the browser."],
            ["RAG + tools", "Upload knowledge and wire function calling with confirmations."],
            ["Ship publicly", "Publish agents and track sessions, latency, and errors."],
          ].map(([title, body], i) => (
            <article
              key={title}
              className="animate-rise rounded-xl border border-[var(--line)] bg-white/80 p-4"
              style={{ animationDelay: `${160 + i * 80}ms` }}
            >
              <h2 className="font-display text-base">{title}</h2>
              <p className="mt-2 text-sm text-[var(--muted)]">{body}</p>
            </article>
          ))}
        </section>
      </div>
    </div>
  );
}
