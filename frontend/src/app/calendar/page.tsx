"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Sparkles, Wrench, X } from "lucide-react";
import { useMemo, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { useAuth } from "@/components/auth-provider";
import { EventModal, type EventDraft } from "@/components/calendar/event-modal";
import { TaskModal } from "@/components/calendar/task-modal";
import { TasksPanel } from "@/components/calendar/tasks-panel";
import { WeekGrid } from "@/components/calendar/week-grid";
import {
  createCalendarEvent,
  createTask,
  deleteCalendarEvent,
  deleteTask,
  extractErrorMessage,
  listCalendarEvents,
  listTasks,
  updateCalendarEvent,
  updateTask,
} from "@/lib/api";
import {
  buildConflictPrompt,
  eventsOverlap,
  getConflictGroups,
} from "@/lib/conflicts";
import { addDays, formatTimeShort, getWeekStart, toDateKey } from "@/lib/date";
import type {
  CalendarEvent,
  CalendarEventCreatePayload,
  Task,
  TaskCreatePayload,
} from "@/types/tempo";

const PENDING_AI_PROMPT_KEY = "tempo_pending_ai_prompt";

export default function CalendarPage() {
  const { profile } = useAuth();
  const queryClient = useQueryClient();

  const [weekStart, setWeekStart] = useState<Date>(() => getWeekStart(new Date()));
  const weekStartKey = toDateKey(weekStart);

  // Modal states
  const [eventDraft, setEventDraft] = useState<EventDraft | null>(null);
  const [eventError, setEventError] = useState<string | null>(null);

  const [taskModalOpen, setTaskModalOpen] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [taskError, setTaskError] = useState<string | null>(null);

  // Conflict report banner state
  const [aiReportPrompt, setAiReportPrompt] = useState<string | null>(null);

  const { data: events = [], isLoading: eventsLoading } = useQuery({
    queryKey: ["calendar-events", weekStartKey],
    queryFn: () => listCalendarEvents(weekStartKey),
  });

  const { data: tasks = [], isLoading: tasksLoading } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => listTasks(),
  });

  const conflictGroups = useMemo(() => getConflictGroups(events), [events]);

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
    },
    onError: (err) => setEventError(extractErrorMessage(err, "Could not save event.")),
  });

  const deleteEventMutation = useMutation({
    mutationFn: (eventId: string) => deleteCalendarEvent(eventId),
    onSuccess: () => {
      setEventDraft(null);
      setEventError(null);
      void queryClient.invalidateQueries({ queryKey: ["calendar-events"] });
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
    },
  });

  function handleReportToAi() {
    const prompt = buildConflictPrompt(conflictGroups);
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem(PENDING_AI_PROMPT_KEY, prompt);
    }
    setAiReportPrompt(prompt);
  }

  function handleFixManually() {
    if (conflictGroups.length === 0) return;
    const firstGroup = conflictGroups[0];
    // Prefer opening a movable event first; fallback to the second event in the conflict.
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
              Click any time slot to add an event, or schedule tasks from your sidebar.
            </p>
          </div>
        </header>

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
                  onClick={handleReportToAi}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Report to AI to fix
                </button>
              </div>
            </div>

            {aiReportPrompt && (
              <div className="animate-fade-in mt-3 flex items-start justify-between gap-3 rounded-xl border border-indigo-200 bg-white/90 p-3 text-xs text-slate-700 dark:border-indigo-900/60 dark:bg-slate-900/90 dark:text-slate-200">
                <div className="space-y-1">
                  <p className="inline-flex items-center gap-1.5 font-semibold text-indigo-700 dark:text-indigo-300">
                    <Check className="h-3.5 w-3.5" />
                    Conflict report queued for Tempo AI
                  </p>
                  <p className="whitespace-pre-line text-slate-600 dark:text-slate-400">
                    {aiReportPrompt}
                  </p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">
                    AI auto-rescheduling will send this automatically once the AI Chat panel is
                    connected, or click any event above to fix it manually right now.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setAiReportPrompt(null)}
                  className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800"
                  aria-label="Dismiss notice"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        )}

        <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
          <WeekGrid
            weekStart={weekStart}
            events={events}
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
            onAddClick={() => {
              setEventError(null);
              setEventDraft({ date: toDateKey(new Date()), startTime: "09:00" });
            }}
          />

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
    </AppShell>
  );
}
