"use client";

import { CalendarPlus, CheckCircle2, Circle, Clock, Plus } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";
import type { Task, TaskStatus } from "@/types/tempo";

const PRIORITY_STYLES: Record<Task["priority"], string> = {
  high: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
  medium: "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300",
  low: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
};

const FILTERS: { id: "all" | TaskStatus; label: string }[] = [
  { id: "all", label: "All" },
  { id: "open", label: "Open" },
  { id: "in_progress", label: "Active" },
  { id: "done", label: "Done" },
];

interface TasksPanelProps {
  tasks: Task[];
  isLoading: boolean;
  onAddTask: () => void;
  onEditTask: (task: Task) => void;
  onToggleDone: (task: Task) => void;
  onScheduleTask: (task: Task) => void;
}

export function TasksPanel({
  tasks,
  isLoading,
  onAddTask,
  onEditTask,
  onToggleDone,
  onScheduleTask,
}: TasksPanelProps) {
  const [filter, setFilter] = useState<"all" | TaskStatus>("all");

  const filtered = filter === "all" ? tasks : tasks.filter((t) => t.status === filter);

  return (
    <aside className="animate-fade-up delay-150 flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5 dark:border-slate-800">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Tasks</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {tasks.filter((t) => t.status !== "done").length} open
          </p>
        </div>
        <button
          type="button"
          onClick={onAddTask}
          className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1.5 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95"
        >
          <Plus className="h-3.5 w-3.5" />
          New
        </button>
      </div>

      <div className="flex gap-1 border-b border-slate-200 px-3 py-2 dark:border-slate-800">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setFilter(f.id)}
            className={cn(
              "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
              filter === f.id
                ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                : "text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      <div className="flex-1 divide-y divide-slate-100 overflow-y-auto p-2 dark:divide-slate-800/80">
        {isLoading && (
          <p className="p-4 text-center text-xs text-slate-500 dark:text-slate-400">
            Loading tasks…
          </p>
        )}

        {!isLoading && filtered.length === 0 && (
          <div className="p-6 text-center">
            <p className="text-sm font-medium text-slate-600 dark:text-slate-300">No tasks yet</p>
            <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
              Add a task to track work or schedule it onto your week.
            </p>
          </div>
        )}

        {filtered.map((task) => {
          const isDone = task.status === "done";
          return (
            <div
              key={task.id}
              className="group flex items-start gap-2.5 rounded-xl p-2.5 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60"
            >
              <button
                type="button"
                onClick={() => onToggleDone(task)}
                aria-label={isDone ? "Mark task open" : "Mark task done"}
                className="mt-0.5 text-slate-400 transition-colors hover:text-indigo-600 dark:hover:text-indigo-400"
              >
                {isDone ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                ) : (
                  <Circle className="h-4 w-4" />
                )}
              </button>

              <button
                type="button"
                onClick={() => onEditTask(task)}
                className="min-w-0 flex-1 text-left"
              >
                <p
                  className={cn(
                    "truncate text-sm font-medium",
                    isDone
                      ? "text-slate-400 line-through dark:text-slate-500"
                      : "text-slate-800 dark:text-slate-100"
                  )}
                >
                  {task.title}
                </p>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span
                    className={cn(
                      "rounded px-1.5 py-0.5 font-semibold capitalize",
                      PRIORITY_STYLES[task.priority]
                    )}
                  >
                    {task.priority}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    {task.category}
                  </span>
                  <span className="inline-flex items-center gap-0.5 text-slate-500 dark:text-slate-400">
                    <Clock className="h-3 w-3" />
                    {task.est_minutes}m
                  </span>
                </div>
              </button>

              {!isDone && (
                <button
                  type="button"
                  onClick={() => onScheduleTask(task)}
                  title="Schedule on calendar"
                  className="rounded-md p-1.5 text-slate-400 opacity-70 transition-all hover:bg-indigo-50 hover:text-indigo-600 hover:opacity-100 dark:hover:bg-indigo-950/60 dark:hover:text-indigo-300"
                >
                  <CalendarPlus className="h-4 w-4" />
                </button>
              )}
            </div>
          );
        })}
      </div>
    </aside>
  );
}
