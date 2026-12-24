"use client";

import {
  AlertCircle,
  CalendarClock,
  Check,
  CheckCircle2,
  Loader2,
  Plus,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { TempoLogo } from "@/components/tempo-logo";
import { formatTimeShort } from "@/lib/date";
import { cn } from "@/lib/utils";
import type { ChatMessageItem, DetectedEvent, PlanOperation } from "@/types/tempo";

const OUTCOME_STYLES: Record<DetectedEvent["outcome"], string> = {
  done: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/60 dark:text-emerald-300",
  missed:
    "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/60 dark:text-rose-300",
  partial:
    "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/60 dark:text-amber-300",
  rescheduled:
    "border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-900/60 dark:bg-indigo-950/60 dark:text-indigo-300",
};

const QUICK_PROMPTS = [
  "Plan my open tasks for this week",
  "Move my next flexible block to tomorrow",
  "I missed my study session today",
];

function describeOp(op: PlanOperation): string {
  switch (op.op) {
    case "create":
      return `Create "${op.title}" (${formatTimeShort(op.start)}–${formatTimeShort(op.end)})${
        op.recurrence === "weekly" ? ", every week" : ""
      }`;
    case "move":
      return `Move block to ${formatTimeShort(op.start)}–${formatTimeShort(op.end)}`;
    case "resize":
      return `Resize block to ${formatTimeShort(op.start)}–${formatTimeShort(op.end)}`;
    case "delete":
      return "Remove block";
  }
}

interface ChatPanelProps {
  title?: string;
  subtitle?: string;
  heightClass?: string;
  messages: ChatMessageItem[];
  isLoading: boolean;
  isSending: boolean;
  error: string | null;
  resolvingPlanId?: string | null;
  onSend: (text: string) => void;
  onClear: () => void;
  onNewConversation?: () => void;
  onQuickApprovePlan?: (planId: string) => void;
  onQuickDeclinePlan?: (planId: string) => void;
  onReviewPlan?: (planId: string) => void;
  onDismissError: () => void;
}

export function ChatPanel({
  title = "Tempo AI",
  subtitle = "Ask to plan, move, or log tasks",
  heightClass = "h-[680px]",
  messages,
  isLoading,
  isSending,
  error,
  resolvingPlanId = null,
  onSend,
  onClear,
  onNewConversation,
  onQuickApprovePlan,
  onQuickDeclinePlan,
  onReviewPlan,
  onDismissError,
}: ChatPanelProps) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isSending]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = draft.trim();
    if (!trimmed || isSending) return;
    onSend(trimmed);
    setDraft("");
  }

  return (
    <div className={cn("flex flex-col", heightClass)}>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <div className="flex min-w-0 items-center gap-2">
          <TempoLogo className="h-6 w-6" />
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-slate-900 dark:text-white">
              {title}
            </h2>
            <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">{subtitle}</p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {onNewConversation && (
            <button
              type="button"
              onClick={onNewConversation}
              title="Start new conversation"
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 transition-all duration-150 hover:bg-slate-50 active:scale-95 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Plus className="h-3 w-3" />
              New
            </button>
          )}
          {messages.length > 0 && (
            <button
              type="button"
              onClick={onClear}
              title="Clear chat history"
              className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-rose-600 dark:hover:bg-slate-800 dark:hover:text-rose-400"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Message List */}
      <div className="flex-1 space-y-3 overflow-y-auto p-3.5">
        {isLoading && (
          <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            Loading conversation…
          </p>
        )}

        {!isLoading && messages.length === 0 && !isSending && (
          <div className="animate-fade-up flex flex-col items-center justify-center py-8 text-center">
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
              <Sparkles className="h-5 w-5" />
            </div>
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
              Chat with Tempo
            </p>
            <p className="mt-1 max-w-[240px] text-xs text-slate-500 dark:text-slate-400">
              Tell Tempo what you finished, missed, or want scheduled this week.
            </p>
            <div className="mt-4 flex w-full flex-col gap-1.5">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSend(prompt)}
                  className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs text-slate-700 transition-all duration-150 hover:border-indigo-300 hover:bg-indigo-50/50 active:scale-[0.99] dark:border-slate-800 dark:bg-slate-800/50 dark:text-slate-300 dark:hover:border-indigo-700 dark:hover:bg-indigo-950/40"
                >
                  “{prompt}”
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => {
          const isUser = msg.role === "user";
          return (
            <div
              key={msg.id}
              className={cn(
                "animate-fade-up flex flex-col gap-1.5",
                isUser ? "items-end" : "items-start"
              )}
            >
              <div
                className={cn(
                  "max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed shadow-sm",
                  isUser
                    ? "rounded-br-sm bg-indigo-600 text-white"
                    : "rounded-bl-sm border border-slate-200 bg-slate-50 text-slate-800 dark:border-slate-800 dark:bg-slate-800/80 dark:text-slate-100"
                )}
              >
                <p className="whitespace-pre-wrap">{msg.text}</p>

                {/* Detected reflection events */}
                {!isUser && msg.detected_events.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5 border-t border-slate-200/70 pt-2 dark:border-slate-700/70">
                    {msg.detected_events.map((ev, idx) => (
                      <span
                        key={`${ev.task_ref}-${idx}`}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold",
                          OUTCOME_STYLES[ev.outcome]
                        )}
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        {ev.task_ref}: {ev.outcome}
                      </span>
                    ))}
                  </div>
                )}

                {/* Plan error warning */}
                {!isUser && msg.plan_error && (
                  <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/50 dark:text-amber-300">
                    <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{msg.plan_error}</span>
                  </div>
                )}

                {/* Proposed Schedule Plan Card */}
                {!isUser && msg.plan_proposal && msg.plan_proposal.operations.length > 0 && (
                  <div className="mt-2.5 rounded-xl border border-indigo-200 bg-white p-2.5 dark:border-indigo-900/60 dark:bg-slate-900">
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-700 dark:text-indigo-300">
                        <CalendarClock className="h-3.5 w-3.5" />
                        Proposed Plan ({msg.plan_proposal.operations.length})
                      </span>
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize",
                          msg.plan_proposal.status === "accepted"
                            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                            : msg.plan_proposal.status === "rejected"
                              ? "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400"
                              : "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                        )}
                      >
                        {msg.plan_proposal.decision && msg.plan_proposal.decision !== "pending"
                          ? msg.plan_proposal.decision
                          : msg.plan_proposal.status}
                      </span>
                    </div>
                    <ul className="space-y-1.5">
                      {msg.plan_proposal.operations.map((op, i) => (
                        <li
                          key={i}
                          className="rounded-lg bg-slate-50 px-2 py-1.5 text-[11px] dark:bg-slate-800/70"
                        >
                          <div className="font-medium text-slate-800 dark:text-slate-100">
                            {describeOp(op)}
                          </div>
                          {op.reason && (
                            <div className="mt-0.5 text-[10px] text-slate-500 dark:text-slate-400">
                              {op.reason}
                            </div>
                          )}
                        </li>
                      ))}
                    </ul>

                    {msg.plan_proposal.status === "pending" &&
                      (onQuickApprovePlan || onQuickDeclinePlan || onReviewPlan) && (
                        <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-slate-200/70 pt-2 dark:border-slate-800">
                          {onReviewPlan && (
                            <button
                              type="button"
                              onClick={() => onReviewPlan(msg.plan_proposal!.id)}
                              className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-1 text-[10px] font-semibold text-indigo-700 transition-colors hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
                            >
                              Review on Calendar
                            </button>
                          )}
                          {onQuickApprovePlan && (
                            <button
                              type="button"
                              disabled={resolvingPlanId === msg.plan_proposal.id}
                              onClick={() => onQuickApprovePlan(msg.plan_proposal!.id)}
                              className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2 py-1 text-[10px] font-semibold text-white transition-colors hover:bg-indigo-700 disabled:opacity-50"
                            >
                              <Check className="h-3 w-3" />
                              Approve
                            </button>
                          )}
                          {onQuickDeclinePlan && (
                            <button
                              type="button"
                              disabled={resolvingPlanId === msg.plan_proposal.id}
                              onClick={() => onQuickDeclinePlan(msg.plan_proposal!.id)}
                              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[10px] font-semibold text-slate-600 transition-colors hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                            >
                              <X className="h-3 w-3" />
                              Decline
                            </button>
                          )}
                        </div>
                      )}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {isSending && (
          <div className="animate-fade-in flex items-start">
            <div className="inline-flex items-center gap-2 rounded-2xl rounded-bl-sm border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-800/80 dark:text-slate-300">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600 dark:text-indigo-400" />
              Tempo is thinking…
            </div>
          </div>
        )}

        <div ref={endRef} />
      </div>

      {/* Error banner (e.g. 503 AI unavailable) */}
      {error && (
        <div className="animate-fade-in mx-3 mb-2 flex items-start justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
          <div className="flex items-start gap-1.5">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={onDismissError}
            className="text-[11px] font-semibold underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Input form */}
      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-2 border-t border-slate-200 p-3 dark:border-slate-800"
      >
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          disabled={isSending}
          placeholder="Ask Tempo to schedule or adjust…"
          className="flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 transition-all duration-150 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-400"
        />
        <button
          type="submit"
          disabled={isSending || !draft.trim()}
          aria-label="Send message"
          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
        </button>
      </form>
    </div>
  );
}
