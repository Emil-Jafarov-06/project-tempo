import { formatTimeShort } from "@/lib/date";
import type { CalendarEvent } from "@/types/tempo";

export interface ConflictGroup {
  id: string;
  events: CalendarEvent[];
}

export interface PositionedEvent {
  event: CalendarEvent;
  col: number;
  totalCols: number;
  hasConflict: boolean;
}

export function eventsOverlap(a: CalendarEvent, b: CalendarEvent): boolean {
  if (a.id === b.id) return false;
  const aStart = new Date(a.start).getTime();
  const aEnd = new Date(a.end).getTime();
  const bStart = new Date(b.start).getTime();
  const bEnd = new Date(b.end).getTime();
  return aStart < bEnd && bStart < aEnd;
}

/** Return the set of event IDs that overlap with at least one other event. */
export function getConflictingEventIds(events: CalendarEvent[]): Set<string> {
  const ids = new Set<string>();
  for (let i = 0; i < events.length; i++) {
    for (let j = i + 1; j < events.length; j++) {
      if (eventsOverlap(events[i], events[j])) {
        ids.add(events[i].id);
        ids.add(events[j].id);
      }
    }
  }
  return ids;
}

/** Group connected overlapping events into conflict clusters. */
export function getConflictGroups(events: CalendarEvent[]): ConflictGroup[] {
  const sorted = [...events].sort(
    (a, b) => new Date(a.start).getTime() - new Date(b.start).getTime()
  );

  const groups: ConflictGroup[] = [];
  let current: CalendarEvent[] = [];
  let maxEnd = -Infinity;

  for (const ev of sorted) {
    const s = new Date(ev.start).getTime();
    const e = new Date(ev.end).getTime();
    if (current.length === 0 || s < maxEnd) {
      current.push(ev);
      maxEnd = Math.max(maxEnd, e);
    } else {
      if (current.length >= 2) {
        groups.push({ id: current.map((x) => x.id).join("-"), events: current });
      }
      current = [ev];
      maxEnd = e;
    }
  }

  if (current.length >= 2) {
    groups.push({ id: current.map((x) => x.id).join("-"), events: current });
  }

  return groups;
}

/**
 * Compute side-by-side column positions for a single day's events
 * so conflicting events are both visible instead of hiding each other.
 */
export function layoutDayEvents(
  dayEvents: CalendarEvent[],
  conflictIds: Set<string>
): PositionedEvent[] {
  const sorted = [...dayEvents].sort((a, b) => {
    const diff = new Date(a.start).getTime() - new Date(b.start).getTime();
    if (diff !== 0) return diff;
    return new Date(b.end).getTime() - new Date(a.end).getTime();
  });

  // Split into connected overlap clusters
  const clusters: CalendarEvent[][] = [];
  let current: CalendarEvent[] = [];
  let maxEnd = -Infinity;

  for (const ev of sorted) {
    const s = new Date(ev.start).getTime();
    const e = new Date(ev.end).getTime();
    if (current.length === 0 || s < maxEnd) {
      current.push(ev);
      maxEnd = Math.max(maxEnd, e);
    } else {
      clusters.push(current);
      current = [ev];
      maxEnd = e;
    }
  }
  if (current.length > 0) clusters.push(current);

  const positioned: PositionedEvent[] = [];

  for (const cluster of clusters) {
    const colEndTimes: number[] = [];
    const assigned: { event: CalendarEvent; col: number }[] = [];

    for (const ev of cluster) {
      const s = new Date(ev.start).getTime();
      const e = new Date(ev.end).getTime();
      let col = colEndTimes.findIndex((endTime) => endTime <= s);
      if (col === -1) {
        col = colEndTimes.length;
        colEndTimes.push(e);
      } else {
        colEndTimes[col] = e;
      }
      assigned.push({ event: ev, col });
    }

    const totalCols = Math.max(1, colEndTimes.length);
    for (const item of assigned) {
      positioned.push({
        event: item.event,
        col: item.col,
        totalCols,
        hasConflict: conflictIds.has(item.event.id),
      });
    }
  }

  return positioned;
}

/** Build a clear prompt describing the conflicts for Tempo's AI planner. */
export function buildConflictPrompt(groups: ConflictGroup[]): string {
  const lines = groups.map((group) => {
    const dayLabel = new Intl.DateTimeFormat("en-US", {
      weekday: "short",
      month: "short",
      day: "numeric",
    }).format(new Date(group.events[0].start));
    const parts = group.events.map(
      (ev) =>
        `"${ev.title}" (${formatTimeShort(ev.start)}–${formatTimeShort(ev.end)}${
          ev.is_fixed ? ", fixed" : ""
        })`
    );
    return `- ${dayLabel}: ${parts.join(" overlaps with ")}`;
  });

  return `Please fix the following schedule conflict(s) by rescheduling movable events:\n${lines.join(
    "\n"
  )}`;
}
