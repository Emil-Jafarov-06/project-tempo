"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckSquare,
  History,
  MessageSquare,
  Sparkles,
  Wrench,
} from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { useAuth } from "@/components/auth-provider";
import { ChatPanel } from "@/components/calendar/chat-panel";
import { EventModal, type EventDraft } from "@/components/calendar/event-modal";
import { HistoryDrawer } from "@/components/calendar/history-drawer";
import { PlanReviewPanel } from "@/components/calendar/plan-review-panel";
import { TaskModal } from "@/components/calendar/task-modal";
import { TasksPanel } from "@/components/calendar/tasks-panel";
import { WeekGrid } from "@/components/calendar/week-grid";
import { useChat } from "@/components/chat-provider";
import {
  createCalendarEvent,
  createTask,
  deleteCalendarEvent,
  deleteTask,
  extractErrorMessage,
  listActionHistory,
  listCalendarEvents,
  listPlanProposals,
  listTasks,
  resolvePlanProposal,
  revertAction,
  updateCalendarEvent,
  updateTask,
} from "@/lib/api";
import {
  buildConflictPrompt,
  eventsOverlap,
  getConflictGroups,
} from "@/lib/conflicts";
import { addDays, formatTimeShort, getWeekStart, toDateKey } from "@/lib/date";
import { cn } from "@/lib/utils";
import type {
  CalendarEvent,
  CalendarEventCreatePayload,
  PlanOperation,
  Task,
  TaskCreatePayload,
} from "@/types/tempo";

type SidebarTab = "tasks" | "chat";

export default function CalendarPage() {
  const { profile } = useAuth();
  const {
    activeConversation,
    messages: chatMessages,
    messagesLoading: chatLoading,
    isSending: chatSending,
    chatError,
    sendMessage,
    clearActiveConversation,
    startNewConversation,
    dismissError,
  } = useChat();
  const queryClient = useQueryClient();

  const [weekStart, setWeekStart] = useState<Date>(() => getWeekStart(new Date()));
  const weekStartKey = toDateKey(weekStart);

  const [sidebarTab, setSidebarTab] = useState<SidebarTab>("tasks");

  // Modal states
  const [eventDraft, setEventDraft] = useState<EventDraft | null>(null);
  const [eventError, setEventError] = useState<string | null>(null);

  const [taskModalOpen, setTaskModalOpen] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [taskError, setTaskError] = useState<string | null>(null);

  // Plan Review state
  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(null);
  const [previewOps, setPreviewOps] = useState<PlanOperation[]>([]);
  const [planError, setPlanError] = useState<string | null>(null);

  // Action History drawer state
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const { data: events = [], isLoading: eventsLoading } = useQuery({
    queryKey: ["calendar-events", weekStartKey],
    queryFn: () => listCalendarEvents(weekStartKey),
  });

  const { data: tasks = [], isLoading: tasksLoading } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => listTasks(),
  });

  const { data: pendingProposals = [] } = useQuery({
    queryKey: ["plan-proposals", "pending"],
    queryFn: () => listPlanProposals("pending"),
  });

  const { data: actionHistory = [], isLoading: historyLoading } = useQuery({
    queryKey: ["action-history"],
    queryFn: listActionHistory,
    enabled: historyOpen,
  });

  const revertActionMutation = useMutation({
    mutationFn: (actionId: string) => revertAction(actionId),
    onMutate: () => setHistoryError(null),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["action-history"] });
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      void queryClient.invalidateQueries({ queryKey: ["plan-proposals"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setHistoryError(extractErrorMessage(err, "Could not undo this action."));
    },
  });

  const activeProposal = useMemo(() => {
    if (pendingProposals.length === 0) return null;
    if (selectedPlanId) {
      const found = pendingProposals.find((p) => p.id === selectedPlanId);
      if (found) return found;
    }
    return pendingProposals[0];
  }, [pendingProposals, selectedPlanId]);

  const conflictGroups = useMemo(() => getConflictGroups(events), [events]);

  const pendingPlansCount = pendingProposals.length;

  const handlePreviewChange = useCallback((ops: PlanOperation[]) => {
    setPreviewOps(ops);
  }, []);

  const resolvePlanMutation = useMutation({
    mutationFn: ({
      planId,
      action,
      operations,
    }: {
      planId: string;
      action: "approve" | "decline";
      operations?: PlanOperation[];
    }) => resolvePlanProposal(planId, action, operations),
    onMutate: () => setPlanError(null),
    onSuccess: () => {
      setPreviewOps([]);
      setSelectedPlanId(null);
      void queryClient.invalidateQueries({ queryKey: ["plan-proposals"] });
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      void queryClient.invalidateQueries({ queryKey: ["chat-messages"] });
      void queryClient.invalidateQueries({ queryKey: ["action-history"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setPlanError(extractErrorMessage(err, "Could not apply plan proposal."));
    },
  });

  const conflictingWithDraft: CalendarEvent[] = useMemo(() => {
    if (!eventDraft?.event) return [];
    return events.filter((ev) => eventsOverlap(eventDraft.event!, ev));
  }, [eventDraft, events]);

  const saveEventMutation = useMutation({
    mutationFn: ({
      payload,
      eventId,
    }: {
      payload: CalendarEventCreatePayload;
      eventId?: string;
    }) => (eventId ? updateCalendarEvent(eventId, payload) : createCalendarEvent(payload)),
    onSuccess: () => {
      setEventDraft(null);
      setEventError(null);
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      void queryClient.invalidateQueries({ queryKey: ["action-history"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => setEventError(extractErrorMessage(err, "Could not save event.")),
  });

  const moveEventMutation = useMutation({
    mutationFn: ({ eventId, start, end }: { eventId: string; start: string; end: string }) =>
      updateCalendarEvent(eventId, { start, end }),
    onMutate: async ({ eventId, start, end }) => {
      await queryClient.cancelQueries({ queryKey: ["calendar-events", weekStartKey] });
      const previous = queryClient.getQueryData<CalendarEvent[]>([
        "calendar-events",
        weekStartKey,
      ]);
      queryClient.setQueryData<CalendarEvent[]>(["calendar-events", weekStartKey], (old = []) =>
        old.map((ev) => (ev.id === eventId ? { ...ev, start, end } : ev))
      );
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) {
        queryClient.setQueryData(["calendar-events", weekStartKey], ctx.previous);
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      void queryClient.invalidateQueries({ queryKey: ["action-history"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const deleteEventMutation = useMutation({
    mutationFn: (eventId: string) => deleteCalendarEvent(eventId),
    onSuccess: () => {
      setEventDraft(null);
      setEventError(null);
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
      void queryClient.invalidateQueries({ queryKey: ["plan-proposals"] });
      void queryClient.invalidateQueries({ queryKey: ["chat-messages"] });
      void queryClient.invalidateQueries({ queryKey: ["action-history"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => setEventError(extractErrorMessage(err, "Could not delete event.")),
  });

  const saveTaskMutation = useMutation({
    mutationFn: ({ payload, taskId }: { payload: TaskCreatePayload; taskId?: string }) =>
      taskId ? updateTask(taskId, payload) : createTask(payload),
    onSuccess: () => {
      setTaskModalOpen(false);
      setEditingTask(null);
      setTaskError(null);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (err) => setTaskError(extractErrorMessage(err, "Could not save task.")),
  });

  const deleteTaskMutation = useMutation({
    mutationFn: (taskId: string) => deleteTask(taskId),
    onSuccess: () => {
      setTaskModalOpen(false);
      setEditingTask(null);
      setTaskError(null);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
    },
    onError: (err) => setTaskError(extractErrorMessage(err, "Could not delete task.")),
  });

  const toggleTaskDoneMutation = useMutation({
    mutationFn: (task: Task) =>
      updateTask(task.id, { status: task.status === "done" ? "open" : "done" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["insights"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  function handleReportToAi() {
    const prompt = buildConflictPrompt(conflictGroups);
    setSidebarTab("chat");
    sendMessage(prompt, weekStartKey);
  }

  function handleFixManually() {
    if (conflictGroups.length === 0) return;
    const firstGroup = conflictGroups[0];
    const movable = firstGroup.events.find((ev) => !ev.is_fixed) ?? firstGroup.events[0];
    setEventError(null);
    setEventDraft({ event: movable });
  }

  return (
    <AppShell>
      <div className="space-y-5">
        <header className="animate-fade-up flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Weekly Calendar
            </h1>
            <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
              Click any time slot to add an event, manage tasks, or chat with Tempo AI.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setHistoryError(null);
              setHistoryOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition-all duration-150 hover:bg-slate-50 active:scale-95 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <History className="h-3.5 w-3.5" />
            History & Undo
          </button>
        </header>

        {/* Active Plan Review Panel (Approve / Edit / Decline) */}
        {activeProposal && (
          <PlanReviewPanel
            proposal={activeProposal}
            events={events}
            resolving={resolvePlanMutation.isPending}
            error={planError}
            onPreviewChange={handlePreviewChange}
            onApprove={(operations) =>
              resolvePlanMutation.mutate({
                planId: activeProposal.id,
                action: "approve",
                operations,
              })
            }
            onDecline={() =>
              resolvePlanMutation.mutate({
                planId: activeProposal.id,
                action: "decline",
              })
            }
            onAskRevise={() => {
              setSidebarTab("chat");
              sendMessage(
                "Can you revise the last proposed plan? I'd like different time slots.",
                weekStartKey
              );
            }}
          />
        )}

        {/* Conflict Alert Banner */}
        {conflictGroups.length > 0 && (
          <div className="animate-fade-up rounded-2xl border border-rose-200 bg-rose-50/90 p-4 shadow-sm dark:border-rose-900/60 dark:bg-rose-950/40">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex items-start gap-3">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-rose-100 text-rose-600 dark:bg-rose-900/60 dark:text-rose-300">
                  <AlertTriangle className="h-4 w-4" />
                </span>
                <div className="space-y-1">
                  <h2 className="text-sm font-semibold text-rose-900 dark:text-rose-200">
                    {conflictGroups.length === 1
                      ? "1 schedule conflict detected this week"
                      : `${conflictGroups.length} schedule conflicts detected this week`}
                  </h2>
                  <ul className="space-y-1 text-xs text-rose-800/90 dark:text-rose-300/90">
                    {conflictGroups.map((group) => (
                      <li key={group.id} className="flex flex-wrap items-center gap-1.5">
                        {group.events.map((ev, idx) => (
                          <span key={ev.id} className="inline-flex items-center gap-1">
                            {idx > 0 && <span className="opacity-60">overlaps</span>}
                            <button
                              type="button"
                              onClick={() => {
                                setEventError(null);
                                setEventDraft({ event: ev });
                              }}
                              className="rounded bg-white/80 px-1.5 py-0.5 font-medium text-rose-900 underline decoration-rose-400/70 underline-offset-2 transition-colors hover:bg-white dark:bg-rose-900/50 dark:text-rose-100 dark:hover:bg-rose-900"
                            >
                              {ev.title} ({formatTimeShort(ev.start)}–{formatTimeShort(ev.end)})
                            </button>
                          </span>
                        ))}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="flex shrink-0 flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleFixManually}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-700 transition-all duration-150 hover:bg-rose-50 active:scale-95 dark:border-rose-800 dark:bg-slate-900 dark:text-rose-300 dark:hover:bg-rose-950"
                >
                  <Wrench className="h-3.5 w-3.5" />
                  Fix manually
                </button>
                <button
                  type="button"
                  disabled={chatSending}
                  onClick={handleReportToAi}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95 disabled:opacity-60"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Report to AI to fix
                </button>
              </div>
            </div>
          </div>
        )}

        <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
          <WeekGrid
            weekStart={weekStart}
            events={events}
            previewOps={activeProposal ? previewOps : []}
            workHours={profile?.work_hours}
            isLoading={eventsLoading}
            onPrevWeek={() => setWeekStart((d) => addDays(d, -7))}
            onToday={() => setWeekStart(getWeekStart(new Date()))}
            onNextWeek={() => setWeekStart((d) => addDays(d, 7))}
            onSlotClick={(date, startTime) => {
              setEventError(null);
              setEventDraft({ date, startTime });
            }}
            onEventClick={(event) => {
              setEventError(null);
              setEventDraft({ event });
            }}
            onEventDrop={(eventId, start, end) =>
              moveEventMutation.mutate({ eventId, start, end })
            }
            onAddClick={() => {
              setEventError(null);
              setEventDraft({ date: toDateKey(new Date()), startTime: "09:00" });
            }}
          />

          {/* Right Sidebar: Tasks / Tempo AI Chat Switcher */}
          <div className="animate-fade-up delay-150 flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="grid grid-cols-2 border-b border-slate-200 bg-slate-50/70 p-1 dark:border-slate-800 dark:bg-slate-950/40">
              <button
                type="button"
                onClick={() => setSidebarTab("tasks")}
                className={cn(
                  "inline-flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold transition-all duration-150",
                  sidebarTab === "tasks"
                    ? "bg-white text-indigo-700 shadow-sm dark:bg-slate-800 dark:text-indigo-300"
                    : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
                )}
              >
                <CheckSquare className="h-3.5 w-3.5" />
                Tasks ({tasks.filter((t) => t.status !== "done").length})
              </button>
              <button
                type="button"
                onClick={() => setSidebarTab("chat")}
                className={cn(
                  "inline-flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold transition-all duration-150",
                  sidebarTab === "chat"
                    ? "bg-white text-indigo-700 shadow-sm dark:bg-slate-800 dark:text-indigo-300"
                    : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
                )}
              >
                <MessageSquare className="h-3.5 w-3.5" />
                Tempo AI
                {pendingPlansCount > 0 && (
                  <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-indigo-600 px-1 text-[10px] font-bold text-white">
                    {pendingPlansCount}
                  </span>
                )}
              </button>
            </div>

            {sidebarTab === "tasks" ? (
              <TasksPanel
                tasks={tasks}
                isLoading={tasksLoading}
                onAddTask={() => {
                  setTaskError(null);
                  setEditingTask(null);
                  setTaskModalOpen(true);
                }}
                onEditTask={(task) => {
                  setTaskError(null);
                  setEditingTask(task);
                  setTaskModalOpen(true);
                }}
                onToggleDone={(task) => toggleTaskDoneMutation.mutate(task)}
                onScheduleTask={(task) => {
                  setEventError(null);
                  setEventDraft({
                    task,
                    date: toDateKey(new Date()),
                    startTime: profile?.work_hours.start || "09:00",
                  });
                }}
              />
            ) : (
              <ChatPanel
                title={activeConversation?.title || "New conversation"}
                messages={chatMessages}
                isLoading={chatLoading}
                isSending={chatSending}
                error={chatError}
                resolvingPlanId={
                  resolvePlanMutation.isPending ? resolvePlanMutation.variables?.planId ?? null : null
                }
                onSend={(text) => sendMessage(text, weekStartKey)}
                onClear={clearActiveConversation}
                onNewConversation={startNewConversation}
                onReviewPlan={(planId) => setSelectedPlanId(planId)}
                onQuickApprovePlan={(planId) =>
                  resolvePlanMutation.mutate({ planId, action: "approve" })
                }
                onQuickDeclinePlan={(planId) =>
                  resolvePlanMutation.mutate({ planId, action: "decline" })
                }
                onDismissError={dismissError}
              />
            )}
          </div>
        </div>
      </div>

      <EventModal
        open={Boolean(eventDraft)}
        draft={eventDraft}
        tasks={tasks}
        conflictingWith={conflictingWithDraft}
        saving={saveEventMutation.isPending || deleteEventMutation.isPending}
        error={eventError}
        onClose={() => {
          setEventDraft(null);
          setEventError(null);
        }}
        onSave={(payload, eventId) => saveEventMutation.mutate({ payload, eventId })}
        onDelete={(eventId) => deleteEventMutation.mutate(eventId)}
      />

      <TaskModal
        open={taskModalOpen}
        task={editingTask}
        saving={saveTaskMutation.isPending || deleteTaskMutation.isPending}
        error={taskError}
        onClose={() => {
          setTaskModalOpen(false);
          setEditingTask(null);
          setTaskError(null);
        }}
        onSave={(payload, taskId) => saveTaskMutation.mutate({ payload, taskId })}
        onDelete={(taskId) => deleteTaskMutation.mutate(taskId)}
      />
      <HistoryDrawer
        open={historyOpen}
        items={actionHistory}
        isLoading={historyLoading}
        revertingId={
          revertActionMutation.isPending ? revertActionMutation.variables ?? null : null
        }
        error={historyError}
        onClose={() => setHistoryOpen(false)}
        onRevert={(actionId) => revertActionMutation.mutate(actionId)}
      />
    </AppShell>
  );
}
