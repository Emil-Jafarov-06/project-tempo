"use client";

import { Check, History, RotateCcw, Sparkles, X } from "lucide-react";

import { cn } from "@/lib/utils";
import type { ActionLogItem, ActionLogType } from "@/types/tempo";

const TYPE_LABEL: Record<ActionLogType, string> = {
  event_created: "Created",
  event_updated: "Updated",
  event_deleted: "Deleted",
  plan_applied: "AI Plan",
};

const TYPE_STYLE: Record<ActionLogType, string> = {
  event_created: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
  event_updated: "bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300",
  event_deleted: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
  plan_applied: "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
};

function formatRelative(iso: string): string {
  const date = new Date(iso);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

interface HistoryDrawerProps {
  open: boolean;
  items: ActionLogItem[];
  isLoading: boolean;
  revertingId: string | null;
  error: string | null;
  onClose: () => void;
  onRevert: (actionId: string) => void;
}

export function HistoryDrawer({
  open,
  items,
  isLoading,
  revertingId,
  error,
  onClose,
  onRevert,
}: HistoryDrawerProps) {
  if (!open) return null;

  return (
    <div
      className="animate-fade-in fixed inset-0 z-50 flex justify-end bg-slate-950/45 backdrop-blur-sm"
      onClick={onClose}
    >
      <aside
        className="animate-scale-in flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Action History
              </h2>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Undo recent calendar changes or applied AI plans
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close history"
            className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <div className="animate-fade-in mx-4 mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </div>
        )}

        <div className="flex-1 divide-y divide-slate-100 overflow-y-auto p-3 dark:divide-slate-800">
          {isLoading && (
            <p className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">
              Loading history…
            </p>
          )}

          {!isLoading && items.length === 0 && (
            <div className="py-12 text-center">
              <History className="mx-auto mb-2 h-6 w-6 text-slate-300 dark:text-slate-600" />
              <p className="text-sm font-medium text-slate-600 dark:text-slate-300">
                No actions recorded yet
              </p>
              <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
                Creating, editing, deleting events, or approving AI plans will show up here.
              </p>
            </div>
          )}

          {items.map((item) => (
            <div
              key={item.id}
              className="flex items-start justify-between gap-3 px-2 py-3"
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center gap-1.5">
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide",
                      TYPE_STYLE[item.action_type]
                    )}
                  >
                    {item.action_type === "plan_applied" && <Sparkles className="h-2.5 w-2.5" />}
                    {TYPE_LABEL[item.action_type]}
                  </span>
                  <span className="text-[11px] text-slate-400 dark:text-slate-500">
                    {formatRelative(item.created_at)}
                  </span>
                </div>
                <p
                  className={cn(
                    "text-xs font-medium",
                    item.can_revert
                      ? "text-slate-800 dark:text-slate-100"
                      : "text-slate-400 line-through dark:text-slate-500"
                  )}
                >
                  {item.summary}
                </p>
              </div>

              {item.can_revert ? (
                <button
                  type="button"
                  disabled={revertingId === item.id}
                  onClick={() => onRevert(item.id)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 transition-all duration-150 hover:border-indigo-300 hover:text-indigo-700 active:scale-95 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-indigo-600 dark:hover:text-indigo-300"
                >
                  <RotateCcw className="h-3 w-3" />
                  {revertingId === item.id ? "Undoing…" : "Undo"}
                </button>
              ) : (
                <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                  <Check className="h-3 w-3" />
                  Reverted
                </span>
              )}
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}
