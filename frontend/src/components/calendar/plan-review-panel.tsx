"use client";

import {
  CalendarClock,
  Check,
  MessageSquare,
  Pencil,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import {
  buildLocalIso,
  formatTimeShort,
  isoToLocalDateInput,
  isoToLocalTimeInput,
} from "@/lib/date";
import { cn } from "@/lib/utils";
import type { CalendarEvent, PlanOperation, PlanProposal } from "@/types/tempo";

interface EditableOp {
  included: boolean;
  op: PlanOperation;
}

const OP_BADGE: Record<PlanOperation["op"], string> = {
  create: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
  move: "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
  resize: "bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300",
  delete: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
};

function formatDayShort(iso: string): string {
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
  }).format(new Date(iso));
}

interface PlanReviewPanelProps {
  proposal: PlanProposal;
  events: CalendarEvent[];
  resolving: boolean;
  error: string | null;
  onPreviewChange: (ops: PlanOperation[]) => void;
  onApprove: (operations: PlanOperation[]) => void;
  onDecline: () => void;
  onAskRevise: () => void;
}

export function PlanReviewPanel({
  proposal,
  events,
  resolving,
  error,
  onPreviewChange,
  onApprove,
  onDecline,
  onAskRevise,
}: PlanReviewPanelProps) {
  const [items, setItems] = useState<EditableOp[]>(() =>
    proposal.operations.map((op) => ({ included: true, op }))
  );
  const [editingIndex, setEditingIndex] = useState<number | null>(null);

  useEffect(() => {
    setItems(proposal.operations.map((op) => ({ included: true, op })));
    setEditingIndex(null);
  }, [proposal.id, proposal.operations]);

  const selectedOps = useMemo(
    () => items.filter((it) => it.included).map((it) => it.op),
    [items]
  );

  useEffect(() => {
    onPreviewChange(selectedOps);
  }, [selectedOps, onPreviewChange]);

  const eventsById = useMemo(() => {
    const map = new Map<string, CalendarEvent>();
    for (const ev of events) map.set(ev.id, ev);
    return map;
  }, [events]);

  function toggleInclude(index: number) {
    setItems((prev) =>
      prev.map((it, i) => (i === index ? { ...it, included: !it.included } : it))
    );
  }

  function updateOpTime(index: number, dateStr: string, startTime: string, endTime: string) {
    if (!dateStr || !startTime || !endTime) return;
    setItems((prev) =>
      prev.map((it, i) => {
        if (i !== index || it.op.op === "delete") return it;
        return {
          ...it,
          op: {
            ...it.op,
            start: buildLocalIso(dateStr, startTime),
            end: buildLocalIso(dateStr, endTime),
          },
        };
      })
    );
  }

  function getTitle(op: PlanOperation): string {
    if (op.op === "create") return op.title;
    const found = eventsById.get(op.event_id);
    return found ? found.title : "Scheduled block";
  }

  const allSelected = selectedOps.length === items.length;

  return (
    <section className="animate-fade-up rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4 shadow-sm dark:border-indigo-800/70 dark:bg-indigo-950/30">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-2.5">
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            <Sparkles className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              Plan Review — {items.length}{" "}
              {items.length === 1 ? "proposed change" : "proposed changes"}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Previewed live as dashed blocks on your calendar. Uncheck or edit any change before
              applying.
            </p>
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={resolving}
            onClick={onAskRevise}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition-all duration-150 hover:bg-slate-50 active:scale-95 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            Ask AI to revise
          </button>
          <button
            type="button"
            disabled={resolving}
            onClick={onDecline}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs font-semibold text-rose-600 transition-all duration-150 hover:bg-rose-50 active:scale-95 disabled:opacity-60 dark:border-rose-900/60 dark:bg-slate-900 dark:text-rose-400 dark:hover:bg-rose-950/50"
          >
            <X className="h-3.5 w-3.5" />
            Decline
          </button>
          <button
            type="button"
            disabled={resolving || selectedOps.length === 0}
            onClick={() => onApprove(selectedOps)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95 disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5" />
            {resolving
              ? "Applying…"
              : allSelected
                ? "Approve all"
                : `Approve selected (${selectedOps.length}/${items.length})`}
          </button>
        </div>
      </div>

      {error && (
        <div className="animate-fade-in mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
          {error}
        </div>
      )}

      <ul className="mt-3 space-y-2">
        {items.map((item, idx) => {
          const { op, included } = item;
          const isEditing = editingIndex === idx && op.op !== "delete";
          const title = getTitle(op);

          return (
            <li
              key={idx}
              className={cn(
                "rounded-xl border bg-white p-3 transition-all duration-150 dark:bg-slate-900",
                included
                  ? "border-slate-200 dark:border-slate-800"
                  : "border-dashed border-slate-200 opacity-55 dark:border-slate-800"
              )}
            >
              <div className="flex items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={included}
                  onChange={() => toggleInclude(idx)}
                  aria-label={`Include ${op.op} ${title}`}
                  className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={cn(
                        "rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide",
                        OP_BADGE[op.op]
                      )}
                    >
                      {op.op}
                    </span>
                    <span className="text-xs font-semibold text-slate-900 dark:text-white">
                      {title}
                    </span>
                    {op.op !== "delete" && (
                      <span className="inline-flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                        <CalendarClock className="h-3 w-3" />
                        {formatDayShort(op.start)}, {formatTimeShort(op.start)}–
                        {formatTimeShort(op.end)}
                      </span>
                    )}
                  </div>

                  {op.reason && (
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      {op.reason}
                    </p>
                  )}

                  {isEditing && (
                    <div className="animate-fade-in mt-2.5 flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2 dark:border-slate-700 dark:bg-slate-800/70">
                      <input
                        type="date"
                        value={isoToLocalDateInput(op.start)}
                        onChange={(e) =>
                          updateOpTime(
                            idx,
                            e.target.value,
                            isoToLocalTimeInput(op.start),
                            isoToLocalTimeInput(op.end)
                          )
                        }
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-600 dark:bg-slate-900"
                      />
                      <input
                        type="time"
                        value={isoToLocalTimeInput(op.start)}
                        onChange={(e) =>
                          updateOpTime(
                            idx,
                            isoToLocalDateInput(op.start),
                            e.target.value,
                            isoToLocalTimeInput(op.end)
                          )
                        }
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-600 dark:bg-slate-900"
                      />
                      <span className="text-xs text-slate-400">–</span>
                      <input
                        type="time"
                        value={isoToLocalTimeInput(op.end)}
                        onChange={(e) =>
                          updateOpTime(
                            idx,
                            isoToLocalDateInput(op.start),
                            isoToLocalTimeInput(op.start),
                            e.target.value
                          )
                        }
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-600 dark:bg-slate-900"
                      />
                      <button
                        type="button"
                        onClick={() => setEditingIndex(null)}
                        className="ml-auto rounded bg-indigo-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-indigo-700"
                      >
                        Done
                      </button>
                    </div>
                  )}
                </div>

                {op.op !== "delete" && included && (
                  <button
                    type="button"
                    onClick={() => setEditingIndex(isEditing ? null : idx)}
                    title="Edit proposed time"
                    className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-indigo-600 dark:hover:bg-slate-800 dark:hover:text-indigo-300"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
