import { UTCDate } from "@date-fns/utc";
import { format, isValid, parseISO } from "date-fns";

/**
 * Every record in Lumen is shown in UTC with fixed English month names, so the server
 * render, the browser render and exported evidence all read the same.
 */
function toUtc(value: string | Date): UTCDate | null {
  const date = typeof value === "string" ? parseISO(value) : value;
  return isValid(date) ? new UTCDate(date) : null;
}

/** "2026-12-01" -> "1 Dec 2026" */
export function formatDay(value: string | Date): string {
  const date = toUtc(value);
  return date ? format(date, "d MMM yyyy") : String(value);
}

/** "2026-12-01T10:14:04Z" -> "1 Dec 2026, 10:14:04 UTC"; unparseable input is returned as is. */
export function formatTimestamp(value: string): string {
  const date = toUtc(value);
  return date ? format(date, "d MMM yyyy, HH:mm:ss") + " UTC" : value;
}

/** The top bar clock: "Tue, 1 Dec 2026 · 10:14 UTC" */
export function formatClock(value: Date): string {
  const date = toUtc(value);
  return date ? format(date, "EEE, d MMM yyyy · HH:mm") + " UTC" : "";
}
