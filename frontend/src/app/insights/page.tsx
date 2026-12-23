"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Clock,
  Flame,
  Plus,
  Sparkles,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import { useState, type FormEvent } from "react";

import { AppShell } from "@/components/app-shell";
import {
  deleteTaskOutcome,
  extractErrorMessage,
  getInsights,
  logTaskOutcome,
} from "@/lib/api";
import { buildLocalIso, toDateKey } from "@/lib/date";
import { cn } from "@/lib/utils";
import type { EventOutcome } from "@/types/tempo";

const INPUT_CLASS =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 transition-all duration-150 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100";

const OUTCOME_BADGE: Record<EventOutcome, string> = {
  done: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
  missed: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
  partial: "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300",
  rescheduled: "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
};

function formatWeekLabel(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00`);
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" }).format(d);
}

function pct(value: number): string {
  return `${Math.round(value * 100)}%`;
}

export default function InsightsPage() {
  const queryClient = useQueryClient();

  const [showLogForm, setShowLogForm] = useState(false);
  const [taskRef, setTaskRef] = useState("");
  const [category, setCategory] = useState("Study");
  const [outcome, setOutcome] = useState<EventOutcome>("done");
  const [dateStr, setDateStr] = useState(() => toDateKey(new Date()));
  const [timeStr, setTimeStr] = useState("10:00");
  const [estMin, setEstMin] = useState("60");
  const [actualMin, setActualMin] = useState("60");
  const [note, setNote] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["insights"],
    queryFn: getInsights,
  });

  const logMutation = useMutation({
    mutationFn: logTaskOutcome,
    onSuccess: () => {
      setTaskRef("");
      setNote("");
      setFormError(null);
      setShowLogForm(false);
      void queryClient.invalidateQueries({ queryKey: ["insights"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => setFormError(extractErrorMessage(err, "Could not log outcome.")),
  });

  const deleteMutation = useMutation({
    mutationFn: deleteTaskOutcome,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["insights"] });
    },
  });

  function handleLogSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    logMutation.mutate({
      task_ref: taskRef,
      category,
      outcome,
      date: dateStr,
      scheduled_start: dateStr && timeStr ? buildLocalIso(dateStr, timeStr) : null,
      estimated_minutes: estMin ? Number(estMin) : null,
      actual_minutes: actualMin ? Number(actualMin) : null,
      note: note.trim() || null,
    });
  }

  const maxWeeklyTotal = Math.max(
    1,
    ...(data?.weekly_history.map((w) => w.total) ?? [1])
  );

  const bestSlotKeys = new Set(
    (data?.best_slots ?? []).map((s) => `${s.weekday}:${s.hours}`)
  );
  const worstSlotKeys = new Set(
    (data?.worst_slots ?? []).map((s) => `${s.weekday}:${s.hours}`)
  );

  return (
    <AppShell>
      <div className="space-y-6">
        <header className="animate-fade-up flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Productivity Insights
            </h1>
            <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
              Track completion streaks, peak focus hours, estimation accuracy, and past weeks.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowLogForm((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95"
          >
            {showLogForm ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
            {showLogForm ? "Close form" : "Log Outcome"}
          </button>
        </header>

        {/* Manual Outcome Log Form */}
        {showLogForm && (
          <form
            onSubmit={handleLogSubmit}
            className="animate-fade-up rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">
              Log Task Outcome
            </h2>
            {formError && (
              <div className="mb-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
                {formError}
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Task name
                </label>
                <input
                  type="text"
                  required
                  value={taskRef}
                  onChange={(e) => setTaskRef(e.target.value)}
                  placeholder="e.g. Algorithms Study"
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Category
                </label>
                <input
                  type="text"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  placeholder="Study, Work, Health…"
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Outcome
                </label>
                <select
                  value={outcome}
                  onChange={(e) => setOutcome(e.target.value as EventOutcome)}
                  className={INPUT_CLASS}
                >
                  <option value="done">Done</option>
                  <option value="partial">Partial</option>
                  <option value="missed">Missed</option>
                  <option value="rescheduled">Rescheduled</option>
                </select>
              </div>
            </div>

            <div className="mt-3 grid gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Date
                </label>
                <input
                  type="date"
                  value={dateStr}
                  onChange={(e) => setDateStr(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Time of day
                </label>
                <input
                  type="time"
                  value={timeStr}
                  onChange={(e) => setTimeStr(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Estimated (min)
                </label>
                <input
                  type="number"
                  min={1}
                  max={1440}
                  value={estMin}
                  onChange={(e) => setEstMin(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Actual (min)
                </label>
                <input
                  type="number"
                  min={1}
                  max={1440}
                  value={actualMin}
                  onChange={(e) => setActualMin(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Optional reflection note…"
                className={cn(INPUT_CLASS, "max-w-md")}
              />
              <button
                type="submit"
                disabled={logMutation.isPending}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition-all hover:bg-indigo-700 active:scale-95 disabled:opacity-60"
              >
                {logMutation.isPending ? "Saving…" : "Save Outcome"}
              </button>
            </div>
          </form>
        )}

        {isLoading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
            Analyzing your schedule history…
          </div>
        )}

        {data && (
          <>
            {/* AI Personalization Progress Bar */}
            <div className="animate-fade-up delay-75 flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <span
                  className={cn(
                    "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl",
                    data.ai_ready
                      ? "bg-emerald-50 text-emerald-600 dark:bg-emerald-950/60 dark:text-emerald-300"
                      : "bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-300"
                  )}
                >
                  <Sparkles className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white">
                    {data.ai_ready
                      ? "AI Schedule Personalization Active"
                      : `Collecting history for AI personalization (${data.sample_size}/${data.min_ai_samples} outcomes)`}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {data.ai_ready
                      ? "Tempo AI automatically uses your best hours, duration factors, and weak spots when planning."
                      : "Complete tasks, reflect in chat, or log outcomes above to unlock personalized AI slot & duration tuning."}
                  </p>
                </div>
              </div>

              {!data.ai_ready && (
                <div className="w-full sm:w-44">
                  <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                    <div
                      className="h-full rounded-full bg-indigo-600 transition-all duration-300"
                      style={{
                        width: `${Math.min(100, (data.sample_size / data.min_ai_samples) * 100)}%`,
                      }}
                    />
                  </div>
                </div>
              )}
            </div>

            {/* 4 KPI Cards */}
            <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="animate-fade-up delay-75 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                  Completion Rate
                </div>
                <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
                  {pct(data.overall_completion_rate)}
                </p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {data.counts.done} of {data.sample_size} logged outcomes
                </p>
              </div>

              <div className="animate-fade-up delay-150 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <Flame className="h-4 w-4 text-amber-500" />
                  Completion Streak
                </div>
                <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
                  {data.current_streak} {data.current_streak === 1 ? "day" : "days"}
                </p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  Best streak: {data.best_streak} {data.best_streak === 1 ? "day" : "days"}
                </p>
              </div>

              <div className="animate-fade-up delay-225 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <Clock className="h-4 w-4 text-indigo-500" />
                  Duration Accuracy
                </div>
                <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
                  {data.avg_duration_factor !== null ? `${data.avg_duration_factor}x` : "—"}
                </p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {data.avg_duration_factor === null
                    ? "Log actual minutes to measure"
                    : data.avg_duration_factor > 1.05
                      ? `Takes ~${Math.round((data.avg_duration_factor - 1) * 100)}% longer than est.`
                      : data.avg_duration_factor < 0.95
                        ? `Finishes ~${Math.round((1 - data.avg_duration_factor) * 100)}% faster`
                        : "Right on estimate"}
                </p>
              </div>

              <div className="animate-fade-up delay-300 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <TrendingUp className="h-4 w-4 text-indigo-500" />
                  Outcomes Mix
                </div>
                <div className="mt-2.5 flex flex-wrap gap-1.5 text-[11px] font-semibold">
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                    {data.counts.done} done
                  </span>
                  <span className="rounded-full bg-rose-50 px-2 py-0.5 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300">
                    {data.counts.missed} missed
                  </span>
                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300">
                    {data.counts.partial} partial
                  </span>
                  <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                    {data.counts.rescheduled} moved
                  </span>
                </div>
              </div>
            </section>

            {/* Charts Grid: Past 4 Weeks + Time Slots */}
            <div className="grid gap-5 lg:grid-cols-2">
              {/* Past 4 Weeks Chart */}
              <section className="animate-fade-up delay-225 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div className="mb-4 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <BarChart3 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                    <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                      Past 4 Weeks Performance
                    </h2>
                  </div>
                  <div className="flex items-center gap-2.5 text-[11px] text-slate-500 dark:text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-emerald-500" /> Done
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-amber-400" /> Partial
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-rose-500" /> Missed
                    </span>
                  </div>
                </div>

                <div className="grid h-52 grid-cols-4 items-end gap-4 pt-4">
                  {data.weekly_history.map((week) => {
                    const heightPct = (week.total / maxWeeklyTotal) * 100;
                    const doneH = week.total > 0 ? (week.done / week.total) * 100 : 0;
                    const partialH =
                      week.total > 0
                        ? ((week.partial + week.rescheduled) / week.total) * 100
                        : 0;
                    const missedH = week.total > 0 ? (week.missed / week.total) * 100 : 0;

                    return (
                      <div
                        key={week.week_start}
                        className="flex h-full flex-col items-center justify-end gap-2"
                      >
                        <span className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                          {week.total > 0 ? pct(week.completion_rate) : "—"}
                        </span>
                        <div className="flex h-36 w-full max-w-[54px] items-end rounded-xl bg-slate-100 p-1 dark:bg-slate-800/70">
                          {week.total > 0 ? (
                            <div
                              className="flex w-full flex-col-reverse overflow-hidden rounded-lg transition-all duration-300"
                              style={{ height: `${Math.max(12, heightPct)}%` }}
                              title={`Done: ${week.done}, Partial/Moved: ${
                                week.partial + week.rescheduled
                              }, Missed: ${week.missed}`}
                            >
                              {doneH > 0 && (
                                <div
                                  className="w-full bg-emerald-500"
                                  style={{ height: `${doneH}%` }}
                                />
                              )}
                              {partialH > 0 && (
                                <div
                                  className="w-full bg-amber-400"
                                  style={{ height: `${partialH}%` }}
                                />
                              )}
                              {missedH > 0 && (
                                <div
                                  className="w-full bg-rose-500"
                                  style={{ height: `${missedH}%` }}
                                />
                              )}
                            </div>
                          ) : (
                            <div className="h-1 w-full rounded bg-slate-200 dark:bg-slate-700" />
                          )}
                        </div>
                        <div className="text-center">
                          <p className="text-xs font-medium text-slate-700 dark:text-slate-200">
                            {formatWeekLabel(week.week_start)}
                          </p>
                          <p className="text-[10px] text-slate-400">
                            {week.scheduled_events} ev
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Best & Worst Time Slots */}
              <section className="animate-fade-up delay-300 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div className="mb-4 flex items-center gap-2">
                  <Clock className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                    Completion by Time Window
                  </h2>
                </div>

                {data.slot_breakdown.length === 0 ? (
                  <div className="flex h-44 flex-col items-center justify-center text-center">
                    <Clock className="mb-2 h-6 w-6 text-slate-300 dark:text-slate-600" />
                    <p className="text-xs font-medium text-slate-600 dark:text-slate-300">
                      No time-slot data yet
                    </p>
                    <p className="mt-1 max-w-xs text-[11px] text-slate-400 dark:text-slate-500">
                      Complete tasks or log outcomes to discover which hours you finish the most
                      work.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {data.slot_breakdown.map((slot) => {
                      const key = `${slot.weekday}:${slot.hours}`;
                      const isBest = bestSlotKeys.has(key);
                      const isWorst = worstSlotKeys.has(key);
                      return (
                        <div key={key} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <div className="flex items-center gap-2">
                              <span className="font-semibold uppercase text-slate-700 dark:text-slate-200">
                                {slot.weekday} · {slot.hours}
                              </span>
                              {isBest && (
                                <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                                  Peak
                                </span>
                              )}
                              {isWorst && (
                                <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-bold text-rose-700 dark:bg-rose-950/60 dark:text-rose-300">
                                  Low
                                </span>
                              )}
                            </div>
                            <span className="font-medium text-slate-600 dark:text-slate-300">
                              {pct(slot.completion_rate)}{" "}
                              <span className="text-[11px] text-slate-400">
                                (n={slot.sample_size})
                              </span>
                            </span>
                          </div>
                          <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                            <div
                              className={cn(
                                "h-full rounded-full transition-all duration-300",
                                isBest
                                  ? "bg-emerald-500"
                                  : isWorst
                                    ? "bg-rose-500"
                                    : "bg-indigo-600"
                              )}
                              style={{ width: `${Math.max(4, slot.completion_rate * 100)}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>

            {/* Category Breakdown & Recent Outcomes */}
            <div className="grid gap-5 lg:grid-cols-2">
              {/* Category Accuracy & Often Missed */}
              <section className="animate-fade-up delay-375 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div className="mb-4 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                    Categories & Duration Factors
                  </h2>
                </div>

                {data.category_breakdown.length === 0 ? (
                  <p className="py-8 text-center text-xs text-slate-400 dark:text-slate-500">
                    Category stats will appear once you log your first task outcome.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {data.category_breakdown.map((cat) => {
                      const highMiss = cat.total >= 2 && cat.miss_rate >= 0.4;
                      return (
                        <div
                          key={cat.category}
                          className="flex items-center justify-between gap-3 rounded-xl border border-slate-200/80 bg-slate-50 px-3.5 py-2.5 dark:border-slate-800 dark:bg-slate-800/50"
                        >
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-semibold text-slate-900 dark:text-white">
                                {cat.category}
                              </span>
                              {highMiss && (
                                <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700 dark:bg-rose-950/60 dark:text-rose-300">
                                  Often missed ({pct(cat.miss_rate)})
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                              {cat.done} done · {cat.missed} missed · {cat.total} total
                            </p>
                          </div>

                          <div className="text-right">
                            <p className="text-xs font-bold text-slate-800 dark:text-slate-100">
                              {pct(cat.completion_rate)}
                            </p>
                            <p className="text-[11px] text-slate-500 dark:text-slate-400">
                              {cat.duration_factor !== null
                                ? `${cat.duration_factor}x time`
                                : "No duration"}
                            </p>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              {/* Recent Outcomes */}
              <section className="animate-fade-up delay-450 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                    Recent Logged Outcomes
                  </h2>
                  <span className="text-xs text-slate-400">Latest {data.recent_outcomes.length}</span>
                </div>

                {data.recent_outcomes.length === 0 ? (
                  <p className="py-8 text-center text-xs text-slate-400 dark:text-slate-500">
                    No outcomes yet. Check off a task on Calendar, reflect in Chat, or click{" "}
                    <span className="font-semibold">Log Outcome</span> above.
                  </p>
                ) : (
                  <div className="max-h-72 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800">
                    {data.recent_outcomes.map((item) => (
                      <div
                        key={item.id}
                        className="group flex items-center justify-between gap-2 py-2.5"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">
                              {item.task_ref}
                            </span>
                            <span
                              className={cn(
                                "rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize",
                                OUTCOME_BADGE[item.outcome]
                              )}
                            >
                              {item.outcome}
                            </span>
                          </div>
                          <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                            {item.date} · {item.category}
                            {item.actual_minutes ? ` · ${item.actual_minutes}m actual` : ""}
                            {item.estimated_minutes ? ` / ${item.estimated_minutes}m est` : ""}
                          </p>
                        </div>

                        <button
                          type="button"
                          onClick={() => deleteMutation.mutate(item.id)}
                          aria-label="Delete outcome"
                          className="rounded p-1 text-slate-400 opacity-0 transition-all hover:text-rose-600 group-hover:opacity-100 dark:hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
