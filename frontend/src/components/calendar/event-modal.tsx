"use client";

import { AlertTriangle, Lock, Repeat, Trash2, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import {
  addMinutesToTime,
  buildLocalIso,
  formatTimeShort,
  isoToLocalDateInput,
  isoToLocalTimeInput,
  toDateKey,
} from "@/lib/date";
import type {
  CalendarEvent,
  CalendarEventCreatePayload,
  Task,
} from "@/types/tempo";

const INPUT_CLASS =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 transition-all duration-150 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100";

export interface EventDraft {
  event?: CalendarEvent;
  date?: string;
  startTime?: string;
  endTime?: string;
  task?: Task;
}

interface EventModalProps {
  open: boolean;
  draft: EventDraft | null;
  tasks: Task[];
  conflictingWith?: CalendarEvent[];
  saving: boolean;
  error: string | null;
  onClose: () => void;
  onSave: (payload: CalendarEventCreatePayload, eventId?: string) => void;
  onDelete: (eventId: string) => void;
}

export function EventModal({
  open,
  draft,
  tasks,
  conflictingWith = [],
  saving,
  error,
  onClose,
  onSave,
  onDelete,
}: EventModalProps) {
  const [title, setTitle] = useState("");
  const [dateStr, setDateStr] = useState(toDateKey(new Date()));
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("10:00");
  const [isFixed, setIsFixed] = useState(false);
  const [isWeekly, setIsWeekly] = useState(false);
  const [repeatUntil, setRepeatUntil] = useState("");
  const [taskId, setTaskId] = useState<string>("");

  useEffect(() => {
    if (!open) return;
    if (draft?.event) {
      const ev = draft.event;
      setTitle(ev.title);
      setDateStr(isoToLocalDateInput(ev.start));
      setStartTime(isoToLocalTimeInput(ev.start));
      setEndTime(isoToLocalTimeInput(ev.end));
      setIsFixed(ev.is_fixed);
      setIsWeekly(ev.recurrence === "weekly");
      setRepeatUntil(ev.recurrence_until ?? "");
      setTaskId(ev.task_id ?? "");
      return;
    }

    const baseDate = draft?.date ?? toDateKey(new Date());
    const baseStart = draft?.startTime ?? "09:00";
    if (draft?.task) {
      setTitle(draft.task.title);
      setDateStr(baseDate);
      setStartTime(baseStart);
      setEndTime(addMinutesToTime(baseStart, draft.task.est_minutes));
      setIsFixed(false);
      setIsWeekly(false);
      setRepeatUntil("");
      setTaskId(draft.task.id);
    } else {
      setTitle("");
      setDateStr(baseDate);
      setStartTime(baseStart);
      setEndTime(draft?.endTime ?? addMinutesToTime(baseStart, 60));
      setIsFixed(false);
      setIsWeekly(false);
      setRepeatUntil("");
      setTaskId("");
    }
  }, [open, draft]);

  if (!open) return null;

  const isEditing = Boolean(draft?.event);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    onSave(
      {
        title,
        start: buildLocalIso(dateStr, startTime),
        end: buildLocalIso(dateStr, endTime),
        is_fixed: isFixed,
        recurrence: isWeekly ? "weekly" : "none",
        recurrence_until: isWeekly && repeatUntil ? repeatUntil : null,
        task_id: taskId || null,
      },
      draft?.event?.id
    );
  }

  return (
    <div
      className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-scale-in w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">
            {isEditing ? "Edit Event" : "New Calendar Event"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {conflictingWith.length > 0 && (
          <div className="animate-fade-in mb-4 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <span className="font-semibold">Schedule conflict:</span> overlaps with{" "}
              {conflictingWith
                .map((ev) => `"${ev.title}" (${formatTimeShort(ev.start)}–${formatTimeShort(ev.end)})`)
                .join(", ")}
              . Adjust the date or time below to resolve.
            </div>
          </div>
        )}

        {error && (
          <div className="animate-fade-in mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="evTitle"
              className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Title
            </label>
            <input
              id="evTitle"
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. CSCI 3509 Lecture, Study Algorithms"
              className={INPUT_CLASS}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label
                htmlFor="evDate"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Date
              </label>
              <input
                id="evDate"
                type="date"
                required
                value={dateStr}
                onChange={(e) => setDateStr(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label
                htmlFor="evStart"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Start
              </label>
              <input
                id="evStart"
                type="time"
                required
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label
                htmlFor="evEnd"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                End
              </label>
              <input
                id="evEnd"
                type="time"
                required
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="evTask"
              className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Linked Task (optional)
            </label>
            <select
              id="evTask"
              value={taskId}
              onChange={(e) => {
                const nextId = e.target.value;
                setTaskId(nextId);
                if (nextId && !title) {
                  const found = tasks.find((t) => t.id === nextId);
                  if (found) setTitle(found.title);
                }
              }}
              className={INPUT_CLASS}
            >
              <option value="">None (standalone event)</option>
              {tasks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title} ({t.est_minutes}m)
                </option>
              ))}
            </select>
          </div>

          <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
            <input
              type="checkbox"
              checked={isFixed}
              onChange={(e) => setIsFixed(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            <div className="text-xs">
              <span className="inline-flex items-center gap-1 font-semibold text-slate-800 dark:text-slate-200">
                <Lock className="h-3.5 w-3.5 text-amber-500" />
                Fixed event (locked)
              </span>
              <p className="mt-0.5 text-slate-500 dark:text-slate-400">
                Classes, work shifts, or meetings. Tempo&apos;s AI will never move or delete fixed
                events.
              </p>
            </div>
          </label>

          <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
            <label className="flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                checked={isWeekly}
                onChange={(e) => setIsWeekly(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <div className="text-xs">
                <span className="inline-flex items-center gap-1 font-semibold text-slate-800 dark:text-slate-200">
                  <Repeat className="h-3.5 w-3.5 text-indigo-500" />
                  Repeats every week
                </span>
                <p className="mt-0.5 text-slate-500 dark:text-slate-400">
                  Shows on this weekday every week (e.g., classes or recurring shifts).
                </p>
              </div>
            </label>

            {isWeekly && (
              <div className="animate-fade-in pl-7">
                <label
                  htmlFor="evRepeatUntil"
                  className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Repeat until (optional, e.g. end of semester)
                </label>
                <div className="flex items-center gap-2">
                  <input
                    id="evRepeatUntil"
                    type="date"
                    min={dateStr}
                    value={repeatUntil}
                    onChange={(e) => setRepeatUntil(e.target.value)}
                    className={INPUT_CLASS}
                  />
                  {repeatUntil && (
                    <button
                      type="button"
                      onClick={() => setRepeatUntil("")}
                      className="text-xs font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                    >
                      Clear
                    </button>
                  )}
                </div>
                <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                  Leave empty to repeat indefinitely.
                </p>
              </div>
            )}
          </div>

          <div className="flex items-center justify-between pt-2">
            {isEditing && draft?.event ? (
              <button
                type="button"
                disabled={saving}
                onClick={() => onDelete(draft.event!.id)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 px-3 py-2 text-xs font-semibold text-rose-600 transition-all duration-150 hover:bg-rose-50 active:scale-95 dark:border-rose-900/60 dark:text-rose-400 dark:hover:bg-rose-950/40"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </button>
            ) : (
              <span />
            )}

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-all duration-150 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-[0.98] disabled:opacity-60"
              >
                {saving ? "Saving…" : isEditing ? "Save changes" : "Add event"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
