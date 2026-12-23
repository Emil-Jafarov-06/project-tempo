/**
 * Lightweight date and week utilities for the weekly calendar grid.
 * Produces timezone-aware ISO-8601 strings (e.g. 2026-12-08T10:00:00+04:00).
 */

export function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

/** Return Monday (00:00 local) of the week containing `date`. */
export function getWeekStart(date: Date = new Date()): Date {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const day = d.getDay(); // 0=Sun, 1=Mon...
  const diff = day === 0 ? -6 : 1 - day;
  d.setDate(d.getDate() + diff);
  return d;
}

export function addDays(date: Date, days: number): Date {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  d.setDate(d.getDate() + days);
  return d;
}

export function toDateKey(date: Date): string {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

export function getWeekDays(weekStart: Date): Date[] {
  return Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));
}

export function isSameDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

/** Format a local YYYY-MM-DD + HH:MM into a timezone-aware ISO string with UTC offset. */
export function buildLocalIso(dateStr: string, timeStr: string): string {
  const [y, m, d] = dateStr.split("-").map(Number);
  const [hh, mm] = timeStr.split(":").map(Number);
  const local = new Date(y, m - 1, d, hh, mm, 0, 0);
  const offsetMin = -local.getTimezoneOffset();
  const sign = offsetMin >= 0 ? "+" : "-";
  const abs = Math.abs(offsetMin);
  const offH = pad2(Math.floor(abs / 60));
  const offM = pad2(abs % 60);
  return `${dateStr}T${pad2(hh)}:${pad2(mm)}:00${sign}${offH}:${offM}`;
}

export function isoToLocalDateInput(iso: string): string {
  return toDateKey(new Date(iso));
}

export function isoToLocalTimeInput(iso: string): string {
  const d = new Date(iso);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

export function addMinutesToTime(timeStr: string, minutes: number): string {
  const [hh, mm] = timeStr.split(":").map(Number);
  const total = Math.min(23 * 60 + 55, hh * 60 + mm + minutes);
  return `${pad2(Math.floor(total / 60))}:${pad2(total % 60)}`;
}

export function formatWeekRange(weekStart: Date): string {
  const weekEnd = addDays(weekStart, 6);
  const fmtMonthDay = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });
  const sameMonth = weekStart.getMonth() === weekEnd.getMonth();
  if (sameMonth) {
    return `${fmtMonthDay.format(weekStart)} – ${weekEnd.getDate()}, ${weekEnd.getFullYear()}`;
  }
  return `${fmtMonthDay.format(weekStart)} – ${fmtMonthDay.format(weekEnd)}, ${weekEnd.getFullYear()}`;
}

export function formatTimeShort(iso: string): string {
  const d = new Date(iso);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}
