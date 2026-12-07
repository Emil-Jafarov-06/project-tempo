"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, Calendar, CheckCircle2, MessageSquare, Sparkles, XCircle } from "lucide-react";

import { getHealth } from "@/lib/api";

function StatusBadge({ label, ok }: { label: string; ok: boolean }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3">
      <span className="text-sm font-medium text-slate-700">{label}</span>
      <span
        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
          ok ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
        }`}
      >
        {ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
        {ok ? "ok" : "unavailable"}
      </span>
    </div>
  );
}

export default function HomePage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 15_000,
  });

  return (
    <main className="mx-auto flex min-h-screen max-w-4xl flex-col justify-center gap-8 px-6 py-12">
      <header className="space-y-2">
        <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
          <Sparkles className="h-3.5 w-3.5" />
          Phase 0 — Fullstack Foundation
        </div>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">Project Tempo</h1>
        <p className="text-slate-600">
          AI-powered weekly scheduling system. Next.js frontend connected to Django DRF backend and
          Tempo AI Service.
        </p>
      </header>

      <section className="space-y-3 rounded-xl border border-slate-200 bg-slate-100/60 p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Activity className="h-4 w-4 text-indigo-600" />
          System Connectivity
        </div>

        {isLoading && <p className="text-sm text-slate-500">Checking backend health…</p>}

        {isError && (
          <p className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            Could not reach the Django backend at{" "}
            <code className="font-mono">
              {process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}
            </code>
            . Start it with <code className="font-mono">python manage.py runserver 8000</code> or{" "}
            <code className="font-mono">docker compose up</code>.
          </p>
        )}

        {data && (
          <div className="grid gap-3 sm:grid-cols-3">
            <StatusBadge label="Django Backend" ok={data.status === "ok"} />
            <StatusBadge label="Database" ok={data.database === "ok"} />
            <StatusBadge label="AI Service" ok={data.ai_service === "ok"} />
          </div>
        )}
      </section>

      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <Calendar className="mb-2 h-5 w-5 text-indigo-600" />
          <h2 className="text-sm font-semibold text-slate-900">Weekly Calendar</h2>
          <p className="mt-1 text-xs text-slate-500">
            Fixed classes/work and flexible task blocks (Phase 2).
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <MessageSquare className="mb-2 h-5 w-5 text-indigo-600" />
          <h2 className="text-sm font-semibold text-slate-900">AI Chat & Plan Review</h2>
          <p className="mt-1 text-xs text-slate-500">
            Chat with Tempo and preview schedule diffs before applying (Phases 3–4).
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <Activity className="mb-2 h-5 w-5 text-indigo-600" />
          <h2 className="text-sm font-semibold text-slate-900">Insights Dashboard</h2>
          <p className="mt-1 text-xs text-slate-500">
            Best time slots, estimation accuracy, and missed categories (Phase 5).
          </p>
        </div>
      </section>
    </main>
  );
}
