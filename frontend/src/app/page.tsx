"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  CheckCircle2,
  Clock,
  Globe,
  Settings,
  Target,
  XCircle,
} from "lucide-react";
import Link from "next/link";

import { AppShell } from "@/components/app-shell";
import { useAuth } from "@/components/auth-provider";
import { getHealth } from "@/lib/api";

function StatusBadge({
  label,
  ok,
  delayClass,
}: {
  label: string;
  ok: boolean;
  delayClass?: string;
}) {
  return (
    <div
      className={`animate-fade-up flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-sm dark:border-slate-800 dark:bg-slate-900 ${delayClass ?? ""}`}
    >
      <span className="text-sm font-medium text-slate-700 dark:text-slate-200">{label}</span>
      <span
        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
          ok
            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
            : "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300"
        }`}
      >
        {ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
        {ok ? "ok" : "unavailable"}
      </span>
    </div>
  );
}

export default function HomePage() {
  const { user, profile } = useAuth();
  const { data: health, isLoading: healthLoading } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 15_000,
  });

  return (
    <AppShell>
      <div className="space-y-8">
        <header className="animate-fade-up flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Welcome{user?.name ? `, ${user.name}` : ""}
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Your account and scheduling preferences are ready for Tempo&apos;s weekly planner.
            </p>
          </div>
          <Link
            href="/settings"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-[0.98]"
          >
            <Settings className="h-4 w-4" />
            Edit Preferences
          </Link>
        </header>

        {profile && (
          <section className="grid gap-4 sm:grid-cols-3">
            <div className="animate-fade-up delay-75 rounded-xl border border-slate-200 bg-white p-5 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                <Globe className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Timezone & Language
              </div>
              <p className="mt-2 text-lg font-semibold text-slate-900 dark:text-white">
                {profile.timezone}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Language: {profile.language}
              </p>
            </div>

            <div className="animate-fade-up delay-150 rounded-xl border border-slate-200 bg-white p-5 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                <Clock className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Work Hours & Breaks
              </div>
              <p className="mt-2 text-lg font-semibold text-slate-900 dark:text-white">
                {profile.work_hours.start} – {profile.work_hours.end}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {profile.break_minutes} min break between blocks
              </p>
            </div>

            <div className="animate-fade-up delay-225 rounded-xl border border-slate-200 bg-white p-5 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                <Target className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Weekly Goals
              </div>
              {profile.goals.length > 0 ? (
                <ul className="mt-2 space-y-1 text-sm text-slate-700 dark:text-slate-300">
                  {profile.goals.slice(0, 3).map((goal, idx) => (
                    <li key={`${goal}-${idx}`} className="truncate">
                      • {goal}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm text-slate-400 dark:text-slate-500">
                  No goals added yet.{" "}
                  <Link
                    href="/settings"
                    className="text-indigo-600 hover:underline dark:text-indigo-400"
                  >
                    Add goals
                  </Link>
                </p>
              )}
            </div>
          </section>
        )}

        <section className="animate-fade-up delay-300 space-y-3 rounded-xl border border-slate-200 bg-slate-100/60 p-5 dark:border-slate-800 dark:bg-slate-900/50">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-200">
            <Activity className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            System Connectivity
          </div>
          {healthLoading && (
            <p className="text-sm text-slate-500 dark:text-slate-400">Checking backend health…</p>
          )}
          {health && (
            <div className="grid gap-3 sm:grid-cols-3">
              <StatusBadge
                label="Django Backend"
                ok={health.status === "ok"}
                delayClass="delay-300"
              />
              <StatusBadge
                label="Database"
                ok={health.database === "ok"}
                delayClass="delay-375"
              />
              <StatusBadge
                label="AI Service"
                ok={health.ai_service === "ok"}
                delayClass="delay-450"
              />
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
