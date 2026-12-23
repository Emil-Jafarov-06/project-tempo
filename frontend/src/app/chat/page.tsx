"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Brain,
  Check,
  MessageSquare,
  Pencil,
  Plus,
  RefreshCw,
  Target,
  Trash2,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AppShell } from "@/components/app-shell";
import { useAuth } from "@/components/auth-provider";
import { ChatPanel } from "@/components/calendar/chat-panel";
import { useChat } from "@/components/chat-provider";
import {
  deleteMemory,
  listMemories,
  resolvePlanProposal,
  updateProfile,
} from "@/lib/api";
import { getWeekStart, toDateKey } from "@/lib/date";
import { cn } from "@/lib/utils";

export default function ChatPage() {
  const router = useRouter();
  const { profile, setProfileState } = useAuth();
  const {
    conversations,
    conversationsLoading,
    activeConversationId,
    activeConversation,
    messages,
    messagesLoading,
    isSending,
    chatError,
    selectConversation,
    startNewConversation,
    sendMessage,
    clearActiveConversation,
    renameConv,
    deleteConv,
    dismissError,
  } = useChat();
  const queryClient = useQueryClient();

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");

  // Goals state
  const [newGoal, setNewGoal] = useState("");
  const [goalSaving, setGoalSaving] = useState(false);

  const weekStartKey = toDateKey(getWeekStart(new Date()));

  const {
    data: memoriesData,
    isLoading: memoriesLoading,
    refetch: refetchMemories,
  } = useQuery({
    queryKey: ["memories"],
    queryFn: listMemories,
  });

  const deleteMemoryMutation = useMutation({
    mutationFn: (memoryId: string) => deleteMemory(memoryId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["memories"] });
    },
  });

  const resolvePlanMutation = useMutation({
    mutationFn: ({ planId, action }: { planId: string; action: "approve" | "decline" }) =>
      resolvePlanProposal(planId, action),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["plan-proposals"] });
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      void queryClient.invalidateQueries({ queryKey: ["chat-messages"] });
    },
  });

  async function handleAddGoal(e: FormEvent) {
    e.preventDefault();
    const trimmed = newGoal.trim();
    if (!trimmed || !profile || goalSaving) return;
    if (profile.goals.includes(trimmed)) {
      setNewGoal("");
      return;
    }
    setGoalSaving(true);
    try {
      const updated = await updateProfile({ goals: [...profile.goals, trimmed] });
      setProfileState(updated);
      setNewGoal("");
    } finally {
      setGoalSaving(false);
    }
  }

  async function handleRemoveGoal(index: number) {
    if (!profile || goalSaving) return;
    setGoalSaving(true);
    try {
      const next = profile.goals.filter((_, i) => i !== index);
      const updated = await updateProfile({ goals: next });
      setProfileState(updated);
    } finally {
      setGoalSaving(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <header className="animate-fade-up flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Conversations & Memory
            </h1>
            <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
              Switch between threads, keep your weekly goals visible, and review what Tempo remembers.
            </p>
          </div>
        </header>

        <div className="grid gap-5 lg:grid-cols-[260px_1fr_300px]">
          {/* Left Pane: Conversations */}
          <aside className="animate-fade-up delay-75 flex h-[680px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between border-b border-slate-200 px-3.5 py-3 dark:border-slate-800">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Conversations
              </span>
              <button
                type="button"
                onClick={startNewConversation}
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95"
              >
                <Plus className="h-3.5 w-3.5" />
                New
              </button>
            </div>

            <div className="flex-1 space-y-1 overflow-y-auto p-2">
              {conversationsLoading && (
                <p className="p-3 text-center text-xs text-slate-500 dark:text-slate-400">
                  Loading threads…
                </p>
              )}

              {!conversationsLoading && conversations.length === 0 && (
                <div className="p-4 text-center">
                  <MessageSquare className="mx-auto mb-2 h-6 w-6 text-slate-300 dark:text-slate-600" />
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    No conversations yet. Start typing to create your first thread.
                  </p>
                </div>
              )}

              {conversations.map((conv) => {
                const isActive = conv.id === activeConversationId;
                const isRenaming = conv.id === renamingId;

                return (
                  <div
                    key={conv.id}
                    className={cn(
                      "group rounded-xl border p-2.5 transition-all duration-150",
                      isActive
                        ? "border-indigo-200 bg-indigo-50/70 dark:border-indigo-800/70 dark:bg-indigo-950/40"
                        : "border-transparent hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    )}
                  >
                    {isRenaming ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          renameConv(conv.id, renameValue);
                          setRenamingId(null);
                          setRenameValue("");
                        }}
                        className="flex items-center gap-1"
                      >
                        <input
                          type="text"
                          autoFocus
                          value={renameValue}
                          onChange={(e) => setRenameValue(e.target.value)}
                          className="min-w-0 flex-1 rounded border border-indigo-400 bg-white px-2 py-1 text-xs text-slate-900 focus:outline-none dark:bg-slate-800 dark:text-slate-100"
                        />
                        <button
                          type="submit"
                          aria-label="Save title"
                          className="rounded p-1 text-emerald-600 hover:bg-emerald-50 dark:text-emerald-400 dark:hover:bg-emerald-950"
                        >
                          <Check className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setRenamingId(null)}
                          aria-label="Cancel rename"
                          className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </form>
                    ) : (
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => selectConversation(conv.id)}
                          className="min-w-0 flex-1 text-left"
                        >
                          <p
                            className={cn(
                              "truncate text-xs font-semibold",
                              isActive
                                ? "text-indigo-900 dark:text-indigo-200"
                                : "text-slate-800 dark:text-slate-200"
                            )}
                          >
                            {conv.title}
                          </p>
                          <p className="mt-0.5 truncate text-[11px] text-slate-500 dark:text-slate-400">
                            {conv.last_message_preview || "Empty conversation"}
                          </p>
                        </button>

                        <div className="flex shrink-0 items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100">
                          <button
                            type="button"
                            onClick={() => {
                              setRenamingId(conv.id);
                              setRenameValue(conv.title);
                            }}
                            aria-label="Rename conversation"
                            className="rounded p-1 text-slate-400 hover:bg-white hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                          >
                            <Pencil className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => deleteConv(conv.id)}
                            aria-label="Delete conversation"
                            className="rounded p-1 text-slate-400 hover:bg-white hover:text-rose-600 dark:hover:bg-slate-800 dark:hover:text-rose-400"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </aside>

          {/* Center Pane: Active Chat (synced with Calendar sidebar) */}
          <section className="animate-fade-up delay-150 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <ChatPanel
              title={activeConversation?.title || "New conversation"}
              subtitle="Synced live with Calendar chat"
              heightClass="h-[680px]"
              messages={messages}
              isLoading={messagesLoading}
              isSending={isSending}
              error={chatError}
              resolvingPlanId={
                resolvePlanMutation.isPending ? resolvePlanMutation.variables?.planId ?? null : null
              }
              onSend={(text) => sendMessage(text, weekStartKey)}
              onClear={clearActiveConversation}
              onReviewPlan={() => router.push("/calendar")}
              onQuickApprovePlan={(planId) =>
                resolvePlanMutation.mutate({ planId, action: "approve" })
              }
              onQuickDeclinePlan={(planId) =>
                resolvePlanMutation.mutate({ planId, action: "decline" })
              }
              onDismissError={dismissError}
            />
          </section>

          {/* Right Pane: Goals & Memory */}
          <aside className="animate-fade-up delay-225 flex h-[680px] flex-col gap-4">
            {/* Goals Card */}
            <div className="flex max-h-[300px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  <Target className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                  Your Goals
                </span>
                <span className="text-[11px] text-slate-400">
                  {profile?.goals.length ?? 0}
                </span>
              </div>

              <div className="flex-1 space-y-1.5 overflow-y-auto p-3">
                {profile && profile.goals.length > 0 ? (
                  profile.goals.map((goal, idx) => (
                    <div
                      key={`${goal}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-200/80 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800 dark:border-slate-800 dark:bg-slate-800/60 dark:text-slate-200"
                    >
                      <span className="truncate">{goal}</span>
                      <button
                        type="button"
                        disabled={goalSaving}
                        onClick={() => handleRemoveGoal(idx)}
                        aria-label={`Remove ${goal}`}
                        className="shrink-0 text-slate-400 transition-colors hover:text-rose-600 dark:hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))
                ) : (
                  <p className="py-3 text-center text-xs text-slate-400 dark:text-slate-500">
                    Add goals so Tempo prioritizes what matters most.
                  </p>
                )}
              </div>

              <form
                onSubmit={handleAddGoal}
                className="flex items-center gap-1.5 border-t border-slate-200 p-2.5 dark:border-slate-800"
              >
                <input
                  type="text"
                  value={newGoal}
                  onChange={(e) => setNewGoal(e.target.value)}
                  placeholder="Add a goal…"
                  className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                />
                <button
                  type="submit"
                  disabled={goalSaving || !newGoal.trim()}
                  aria-label="Add goal"
                  className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white transition-all hover:bg-indigo-700 active:scale-95 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              </form>
            </div>

            {/* Memory Card ("What Tempo knows about me") */}
            <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-800">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  <Brain className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                  Tempo Memory
                </span>
                <button
                  type="button"
                  onClick={() => void refetchMemories()}
                  title="Refresh memories"
                  className="rounded p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="flex-1 space-y-2 overflow-y-auto p-3">
                {memoriesLoading && (
                  <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                    Loading memories…
                  </p>
                )}

                {!memoriesLoading && memoriesData && !memoriesData.available && (
                  <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-3.5 text-center dark:border-slate-700 dark:bg-slate-800/40">
                    <Brain className="mx-auto mb-1.5 h-5 w-5 text-slate-400" />
                    <p className="text-xs font-medium text-slate-700 dark:text-slate-200">
                      Memory sync pending
                    </p>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
                      {memoriesData.detail ||
                        "Facts and habits Tempo learns from your chats will appear here once the AI Memory Manager is active."}
                    </p>
                  </div>
                )}

                {!memoriesLoading &&
                  memoriesData?.available &&
                  memoriesData.memories.length === 0 && (
                    <p className="py-4 text-center text-xs text-slate-400 dark:text-slate-500">
                      No saved memories yet. Mention habits or preferences in chat (e.g., “I focus
                      best in the morning”).
                    </p>
                  )}

                {!memoriesLoading &&
                  memoriesData?.available &&
                  memoriesData.memories.map((mem) => {
                    const text = mem.content || mem.text || "";
                    const tag = mem.type || mem.kind;
                    return (
                      <div
                        key={mem.id}
                        className="group flex items-start justify-between gap-2 rounded-xl border border-slate-200/80 bg-slate-50 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-800/60"
                      >
                        <div className="min-w-0 space-y-1">
                          <p className="leading-snug text-slate-800 dark:text-slate-200">{text}</p>
                          {(tag || mem.importance) && (
                            <div className="flex flex-wrap gap-1">
                              {tag && (
                                <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold capitalize text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                                  {tag}
                                </span>
                              )}
                              {mem.importance && (
                                <span className="rounded bg-slate-200/70 px-1.5 py-0.5 text-[10px] capitalize text-slate-600 dark:bg-slate-700 dark:text-slate-300">
                                  {mem.importance}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => deleteMemoryMutation.mutate(mem.id)}
                          aria-label="Forget memory"
                          className="shrink-0 rounded p-1 text-slate-400 opacity-0 transition-all hover:text-rose-600 group-hover:opacity-100 dark:hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    );
                  })}
              </div>
            </div>
          </aside>
        </div>
      </div>
    </AppShell>
  );
}
