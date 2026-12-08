"use client";

import { Check, Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { AppShell } from "@/components/app-shell";
import { useAuth } from "@/components/auth-provider";
import { extractErrorMessage, updateProfile } from "@/lib/api";

const COMMON_TIMEZONES = [
  "Asia/Baku",
  "UTC",
  "Europe/London",
  "Europe/Berlin",
  "Europe/Istanbul",
  "Asia/Dubai",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
];

const INPUT_CLASS =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 transition-all duration-150 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-400";

export default function SettingsPage() {
  const { profile, setProfileState } = useAuth();

  const [timezone, setTimezone] = useState("Asia/Baku");
  const [language, setLanguage] = useState("en");
  const [workStart, setWorkStart] = useState("09:00");
  const [workEnd, setWorkEnd] = useState("18:00");
  const [breakMinutes, setBreakMinutes] = useState(10);
  const [goals, setGoals] = useState<string[]>([]);
  const [newGoal, setNewGoal] = useState("");

  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!profile) return;
    setTimezone(profile.timezone);
    setLanguage(profile.language);
    setWorkStart(profile.work_hours.start);
    setWorkEnd(profile.work_hours.end);
    setBreakMinutes(profile.break_minutes);
    setGoals(profile.goals);
  }, [profile]);

  function addGoal() {
    const trimmed = newGoal.trim();
    if (!trimmed) return;
    if (!goals.includes(trimmed)) {
      setGoals([...goals, trimmed]);
    }
    setNewGoal("");
  }

  function removeGoal(index: number) {
    setGoals(goals.filter((_, i) => i !== index));
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSaved(false);
    setSaving(true);
    try {
      const updated = await updateProfile({
        timezone,
        language,
        work_hours: { start: workStart, end: workEnd },
        break_minutes: Number(breakMinutes),
        goals,
      });
      setProfileState(updated);
      setSaved(true);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to save preferences."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="animate-fade-up">
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            Schedule Preferences
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Tempo&apos;s AI planner uses these rules when proposing weekly schedules.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="animate-fade-up delay-75 space-y-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          {error && (
            <div className="animate-fade-in rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
              {error}
            </div>
          )}

          {saved && (
            <div className="animate-fade-in flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/50 dark:text-emerald-300">
              <Check className="h-4 w-4" />
              Preferences saved.
            </div>
          )}

          <div className="animate-fade-up delay-150 grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="timezone"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Timezone (IANA)
              </label>
              <input
                id="timezone"
                list="common-timezones"
                required
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                className={INPUT_CLASS}
              />
              <datalist id="common-timezones">
                {COMMON_TIMEZONES.map((tz) => (
                  <option key={tz} value={tz} />
                ))}
              </datalist>
              <button
                type="button"
                onClick={() =>
                  setTimezone(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC")
                }
                className="mt-1 text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
              >
                Detect browser timezone
              </button>
            </div>

            <div>
              <label
                htmlFor="language"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                AI Assistant Language
              </label>
              <select
                id="language"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className={INPUT_CLASS}
              >
                <option value="en">English (en)</option>
                <option value="az">Azərbaycanca (az)</option>
                <option value="ru">Русский (ru)</option>
                <option value="tr">Türkçe (tr)</option>
              </select>
            </div>
          </div>

          <div className="animate-fade-up delay-225 grid gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="workStart"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Workday Start
              </label>
              <input
                id="workStart"
                type="time"
                required
                value={workStart}
                onChange={(e) => setWorkStart(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label
                htmlFor="workEnd"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Workday End
              </label>
              <input
                id="workEnd"
                type="time"
                required
                value={workEnd}
                onChange={(e) => setWorkEnd(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label
                htmlFor="breakMinutes"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Break Between Blocks (min)
              </label>
              <input
                id="breakMinutes"
                type="number"
                min={0}
                max={120}
                required
                value={breakMinutes}
                onChange={(e) => setBreakMinutes(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="animate-fade-up delay-300">
            <label
              htmlFor="newGoal"
              className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Weekly Goals
            </label>
            <div className="flex gap-2">
              <input
                id="newGoal"
                type="text"
                value={newGoal}
                onChange={(e) => setNewGoal(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addGoal();
                  }
                }}
                placeholder="e.g. Finish CSCI 3509 milestones, Gym 3x/week"
                className={INPUT_CLASS}
              />
              <button
                type="button"
                onClick={addGoal}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-all duration-150 hover:bg-slate-50 active:scale-95 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <Plus className="h-4 w-4" />
                Add
              </button>
            </div>

            {goals.length > 0 && (
              <ul className="mt-3 space-y-2">
                {goals.map((goal, idx) => (
                  <li
                    key={`${goal}-${idx}`}
                    className="animate-fade-up flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 transition-colors dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-200"
                  >
                    <span>{goal}</span>
                    <button
                      type="button"
                      onClick={() => removeGoal(idx)}
                      className="text-slate-400 hover:text-rose-600 dark:hover:text-rose-400"
                      aria-label={`Remove ${goal}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="animate-fade-up delay-375 flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-[0.98] disabled:opacity-60"
            >
              {saving ? "Saving…" : "Save preferences"}
            </button>
          </div>
        </form>
      </div>
    </AppShell>
  );
}
