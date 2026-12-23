"use client";

import { Trash2, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { buildLocalIso, isoToLocalDateInput, isoToLocalTimeInput } from "@/lib/date";
import type { Task, TaskCreatePayload, TaskPriority, TaskStatus } from "@/types/tempo";

const INPUT_CLASS =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 transition-all duration-150 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100";

interface TaskModalProps {
  open: boolean;
  task: Task | null;
  saving: boolean;
  error: string | null;
  onClose: () => void;
  onSave: (payload: TaskCreatePayload, taskId?: string) => void;
  onDelete: (taskId: string) => void;
}

export function TaskModal({
  open,
  task,
  saving,
  error,
  onClose,
  onSave,
  onDelete,
}: TaskModalProps) {
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("Study");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [estMinutes, setEstMinutes] = useState(60);
  const [status, setStatus] = useState<TaskStatus>("open");
  const [deadlineDate, setDeadlineDate] = useState("");
  const [deadlineTime, setDeadlineTime] = useState("18:00");

  useEffect(() => {
    if (!open) return;
    if (task) {
      setTitle(task.title);
      setCategory(task.category);
      setPriority(task.priority);
      setEstMinutes(task.est_minutes);
      setStatus(task.status);
      if (task.deadline) {
        setDeadlineDate(isoToLocalDateInput(task.deadline));
        setDeadlineTime(isoToLocalTimeInput(task.deadline));
      } else {
        setDeadlineDate("");
        setDeadlineTime("18:00");
      }
    } else {
      setTitle("");
      setCategory("Study");
      setPriority("medium");
      setEstMinutes(60);
      setStatus("open");
      setDeadlineDate("");
      setDeadlineTime("18:00");
    }
  }, [open, task]);

  if (!open) return null;

  const isEditing = Boolean(task);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const deadline = deadlineDate ? buildLocalIso(deadlineDate, deadlineTime || "18:00") : null;
    onSave(
      {
        title,
        category,
        priority,
        est_minutes: Number(estMinutes),
        status,
        deadline,
      },
      task?.id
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
            {isEditing ? "Edit Task" : "New Task"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <div className="animate-fade-in mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="taskTitle"
              className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Title
            </label>
            <input
              id="taskTitle"
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Finish Algorithms Lab 4"
              className={INPUT_CLASS}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="taskCategory"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Category
              </label>
              <input
                id="taskCategory"
                type="text"
                required
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="Study, Work, Health…"
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label
                htmlFor="taskEst"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Duration (min)
              </label>
              <input
                id="taskEst"
                type="number"
                min={5}
                max={1440}
                step={5}
                required
                value={estMinutes}
                onChange={(e) => setEstMinutes(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="taskPriority"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Priority
              </label>
              <select
                id="taskPriority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskPriority)}
                className={INPUT_CLASS}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="taskStatus"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Status
              </label>
              <select
                id="taskStatus"
                value={status}
                onChange={(e) => setStatus(e.target.value as TaskStatus)}
                className={INPUT_CLASS}
              >
                <option value="open">Open</option>
                <option value="in_progress">In Progress</option>
                <option value="done">Done</option>
              </select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="taskDeadlineDate"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Deadline Date (optional)
              </label>
              <input
                id="taskDeadlineDate"
                type="date"
                value={deadlineDate}
                onChange={(e) => setDeadlineDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label
                htmlFor="taskDeadlineTime"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Deadline Time
              </label>
              <input
                id="taskDeadlineTime"
                type="time"
                disabled={!deadlineDate}
                value={deadlineTime}
                onChange={(e) => setDeadlineTime(e.target.value)}
                className={`${INPUT_CLASS} disabled:opacity-50`}
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            {isEditing && task ? (
              <button
                type="button"
                disabled={saving}
                onClick={() => onDelete(task.id)}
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
                {saving ? "Saving…" : isEditing ? "Save changes" : "Add task"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
