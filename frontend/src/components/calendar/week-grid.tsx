"use client";

import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Lock,
  Plus,
  Repeat,
  Sparkles,
} from "lucide-react";

import { getConflictingEventIds, layoutDayEvents } from "@/lib/conflicts";

import {
  formatTimeShort,
  formatWeekRange,
  getWeekDays,
  isSameDay,
  pad2,
  toDateKey,
} from "@/lib/date";
import { cn } from "@/lib/utils";
import type { CalendarEvent, PlanOperation, WorkHours } from "@/types/tempo";

const START_HOUR = 6;
const END_HOUR = 23;
const HOUR_HEIGHT = 52; // px per hour
const HOURS = Array.from({ length: END_HOUR - START_HOUR }, (_, i) => START_HOUR + i);
const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function parseHourDecimal(hhmm?: string): number | null {
  if (!hhmm) return null;
  const [h, m] = hhmm.split(":").map(Number);
  if (Number.isNaN(h) || Number.isNaN(m)) return null;
  return h + m / 60;
}

interface WeekGridProps {
  weekStart: Date;
  events: CalendarEvent[];
  previewOps?: PlanOperation[];
  workHours?: WorkHours;
  isLoading: boolean;
  onPrevWeek: () => void;
  onToday: () => void;
  onNextWeek: () => void;
  onSlotClick: (dateStr: string, startTime: string) => void;
  onEventClick: (event: CalendarEvent) => void;
  onAddClick: () => void;
}

export function WeekGrid({
  weekStart,
  events,
  previewOps = [],
  workHours,
  isLoading,
  onPrevWeek,
  onToday,
  onNextWeek,
  onSlotClick,
  onEventClick,
  onAddClick,
}: WeekGridProps) {
  const days = getWeekDays(weekStart);
  const today = new Date();
  const workStartH = parseHourDecimal(workHours?.start);
  const workEndH = parseHourDecimal(workHours?.end);
  const conflictIds = getConflictingEventIds(events);

  const eventsById = new Map<string, CalendarEvent>();
  const eventsByDay = new Map<string, CalendarEvent[]>();
  for (const ev of events) {
    eventsById.set(ev.id, ev);
    const key = toDateKey(new Date(ev.start));
    const list = eventsByDay.get(key) ?? [];
    list.push(ev);
    eventsByDay.set(key, list);
  }

  // Track which existing events are moved/resized or deleted in the active Plan Review preview
  const movedEventIds = new Set<string>();
  const deletedEventIds = new Set<string>();
  const ghostsByDay = new Map<
    string,
    { key: string; title: string; start: string; end: string; kind: "create" | "move" | "resize" }[]
  >();

  previewOps.forEach((op, idx) => {
    if (op.op === "delete") {
      deletedEventIds.add(op.event_id);
      return;
    }
    if (op.op === "move" || op.op === "resize") {
      const target = eventsById.get(op.event_id);
      if (!target) return;
      movedEventIds.add(op.event_id);
      const dateKey = toDateKey(new Date(op.start));
      const list = ghostsByDay.get(dateKey) ?? [];
      list.push({
        key: `ghost-${idx}-${op.start}`,
        title: target.title,
        start: op.start,
        end: op.end,
        kind: op.op,
      });
      ghostsByDay.set(dateKey, list);
      return;
    }
    const dateKey = toDateKey(new Date(op.start));
    const list = ghostsByDay.get(dateKey) ?? [];
    list.push({
      key: `ghost-${idx}-${op.start}`,
      title: op.title,
      start: op.start,
      end: op.end,
      kind: op.op,
    });
    ghostsByDay.set(dateKey, list);
  });

  return (
    <section className="animate-fade-up delay-75 flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <div className="inline-flex items-center rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800">
            <button
              type="button"
              onClick={onPrevWeek}
              aria-label="Previous week"
              className="p-1.5 text-slate-600 transition-colors hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-700"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onToday}
              className="border-x border-slate-200 px-3 py-1 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              Today
            </button>
            <button
              type="button"
              onClick={onNextWeek}
              aria-label="Next week"
              className="p-1.5 text-slate-600 transition-colors hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-700"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white sm:text-base">
            {formatWeekRange(weekStart)}
          </h2>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden items-center gap-3 text-xs text-slate-500 dark:text-slate-400 sm:flex">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-amber-500/80" />
              Fixed
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" />
              Flexible
            </span>
            {conflictIds.size > 0 && (
              <span className="inline-flex items-center gap-1.5 font-medium text-rose-600 dark:text-rose-400">
                <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
                Conflict
              </span>
            )}
            {previewOps.length > 0 && (
              <span className="inline-flex items-center gap-1.5 font-medium text-emerald-600 dark:text-emerald-400">
                <span className="h-2.5 w-2.5 rounded-sm border border-dashed border-emerald-500 bg-emerald-500/20" />
                Proposed
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onAddClick}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Event
          </button>
        </div>
      </div>

      {/* Day Header Row */}
      <div className="overflow-x-auto">
        <div className="min-w-[680px]">
          <div className="grid grid-cols-[56px_repeat(7,1fr)] border-b border-slate-200 bg-slate-50/70 dark:border-slate-800 dark:bg-slate-900/80">
            <div className="px-2 py-2.5 text-right text-[11px] font-medium text-slate-400">
              {isLoading ? "…" : ""}
            </div>
            {days.map((day, idx) => {
              const isToday = isSameDay(day, today);
              return (
                <div
                  key={toDateKey(day)}
                  className="border-l border-slate-200 px-2 py-2 text-center dark:border-slate-800"
                >
                  <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    {DAY_NAMES[idx]}
                  </div>
                  <div
                    className={cn(
                      "mx-auto mt-0.5 flex h-7 w-7 items-center justify-center rounded-full text-sm font-semibold",
                      isToday
                        ? "bg-indigo-600 text-white"
                        : "text-slate-800 dark:text-slate-200"
                    )}
                  >
                    {day.getDate()}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Scrollable Time Grid */}
          <div className="max-h-[620px] overflow-y-auto">
            <div
              className="relative grid grid-cols-[56px_repeat(7,1fr)]"
              style={{ height: HOURS.length * HOUR_HEIGHT }}
            >
              {/* Time Labels Column */}
              <div className="relative">
                {HOURS.map((hour, i) => (
                  <div
                    key={hour}
                    style={{ top: i * HOUR_HEIGHT, height: HOUR_HEIGHT }}
                    className="absolute inset-x-0 pr-2 text-right text-[11px] font-medium text-slate-400 dark:text-slate-500"
                  >
                    <span className="-top-2 relative">{pad2(hour)}:00</span>
                  </div>
                ))}
              </div>

              {/* 7 Day Columns */}
              {days.map((day) => {
                const dateKey = toDateKey(day);
                const dayEvents = eventsByDay.get(dateKey) ?? [];

                return (
                  <div
                    key={dateKey}
                    className="relative border-l border-slate-200 dark:border-slate-800"
                  >
                    {/* Clickable hour slots */}
                    {HOURS.map((hour, i) => {
                      const outsideWork =
                        workStartH !== null &&
                        workEndH !== null &&
                        (hour < workStartH || hour >= workEndH);
                      return (
                        <button
                          key={hour}
                          type="button"
                          onClick={() => onSlotClick(dateKey, `${pad2(hour)}:00`)}
                          aria-label={`Add event on ${dateKey} at ${pad2(hour)}:00`}
                          style={{ top: i * HOUR_HEIGHT, height: HOUR_HEIGHT }}
                          className={cn(
                            "absolute inset-x-0 border-b border-slate-100 text-left transition-colors hover:bg-indigo-50/40 dark:border-slate-800/70 dark:hover:bg-indigo-950/30",
                            outsideWork && "bg-slate-50/70 dark:bg-slate-950/40"
                          )}
                        />
                      );
                    })}

                    {/* Positioned Event Blocks (side-by-side when overlapping) */}
                    {layoutDayEvents(dayEvents, conflictIds).map(
                      ({ event: ev, col, totalCols, hasConflict }) => {
                        const s = new Date(ev.start);
                        const e = new Date(ev.end);
                        const startDec = s.getHours() + s.getMinutes() / 60;
                        const endDec = e.getHours() + e.getMinutes() / 60;
                        const clampedStart = Math.max(START_HOUR, startDec);
                        const clampedEnd = Math.min(
                          END_HOUR,
                          Math.max(clampedStart + 0.5, endDec)
                        );
                        const top = (clampedStart - START_HOUR) * HOUR_HEIGHT;
                        const height = Math.max(24, (clampedEnd - clampedStart) * HOUR_HEIGHT - 2);
                        const widthPct = 100 / totalCols;
                        const leftPct = col * widthPct;
                        const isBeingMoved = movedEventIds.has(ev.id);
                        const isBeingDeleted = deletedEventIds.has(ev.id);

                        return (
                          <button
                            key={ev.id}
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              onEventClick(ev);
                            }}
                            style={{
                              top: top + 1,
                              height,
                              left: `calc(${leftPct}% + 2px)`,
                              width: `calc(${widthPct}% - 4px)`,
                            }}
                            className={cn(
                              "animate-fade-in absolute z-10 overflow-hidden rounded-lg border px-1.5 py-1 text-left text-xs shadow-sm transition-all duration-150 hover:z-20 hover:shadow-md active:scale-[0.99]",
                              isBeingDeleted
                                ? "border-dashed border-rose-500 bg-rose-50/70 text-rose-800 line-through opacity-65 dark:bg-rose-950/60 dark:text-rose-300"
                                : isBeingMoved
                                  ? "border-dashed border-slate-400 bg-slate-100/70 text-slate-600 line-through opacity-55 dark:border-slate-600 dark:bg-slate-800/60 dark:text-slate-400"
                                  : hasConflict
                                    ? "border-rose-500 bg-rose-50/95 text-rose-950 ring-1 ring-rose-500/40 dark:border-rose-500 dark:bg-rose-950/90 dark:text-rose-100"
                                    : ev.is_fixed
                                      ? "border-amber-300/80 bg-amber-50/95 text-amber-950 dark:border-amber-700/60 dark:bg-amber-950/80 dark:text-amber-100"
                                      : "border-indigo-300/80 bg-indigo-50/95 text-indigo-950 dark:border-indigo-700/60 dark:bg-indigo-950/85 dark:text-indigo-100"
                            )}
                          >
                            <div className="flex items-center gap-1 font-semibold leading-tight">
                              {hasConflict ? (
                                <AlertTriangle className="h-3 w-3 shrink-0 text-rose-600 dark:text-rose-400" />
                              ) : ev.is_fixed ? (
                                <Lock className="h-3 w-3 shrink-0 text-amber-600 dark:text-amber-400" />
                              ) : ev.source === "ai" ? (
                                <Sparkles className="h-3 w-3 shrink-0 text-indigo-500 dark:text-indigo-400" />
                              ) : null}
                              <span className="truncate">{ev.title}</span>
                              {ev.recurrence === "weekly" && (
                                <Repeat
                                  className="ml-auto h-3 w-3 shrink-0 opacity-70"
                                  aria-label="Repeats weekly"
                                />
                              )}
                            </div>
                            {height >= 36 && (
                              <div className="mt-0.5 truncate text-[10px] opacity-75">
                                {formatTimeShort(ev.start)} – {formatTimeShort(ev.end)}
                              </div>
                            )}
                          </button>
                        );
                      }
                    )}

                    {/* Plan Review Ghost Preview Blocks */}
                    {(ghostsByDay.get(dateKey) ?? []).map((ghost) => {
                      const s = new Date(ghost.start);
                      const e = new Date(ghost.end);
                      const startDec = s.getHours() + s.getMinutes() / 60;
                      const endDec = e.getHours() + e.getMinutes() / 60;
                      const clampedStart = Math.max(START_HOUR, startDec);
                      const clampedEnd = Math.min(
                        END_HOUR,
                        Math.max(clampedStart + 0.5, endDec)
                      );
                      const top = (clampedStart - START_HOUR) * HOUR_HEIGHT;
                      const height = Math.max(24, (clampedEnd - clampedStart) * HOUR_HEIGHT - 2);

                      return (
                        <div
                          key={ghost.key}
                          style={{ top: top + 1, height, left: "3px", right: "3px" }}
                          className="animate-fade-in pointer-events-none absolute z-20 overflow-hidden rounded-lg border-2 border-dashed border-emerald-500 bg-emerald-50/90 px-2 py-1 text-left text-xs text-emerald-950 shadow-md dark:border-emerald-400 dark:bg-emerald-950/85 dark:text-emerald-100"
                        >
                          <div className="flex items-center gap-1 font-semibold leading-tight">
                            <Sparkles className="h-3 w-3 shrink-0 text-emerald-600 dark:text-emerald-400" />
                            <span className="truncate">
                              {ghost.kind === "create" ? "+ " : "→ "}
                              {ghost.title}
                            </span>
                          </div>
                          {height >= 36 && (
                            <div className="mt-0.5 truncate text-[10px] opacity-80">
                              {formatTimeShort(ghost.start)} – {formatTimeShort(ghost.end)}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
