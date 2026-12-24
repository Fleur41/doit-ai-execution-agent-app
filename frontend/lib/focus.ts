import type { FocusSession } from "@/types/api";

/** Seconds left, always derived from server timestamps so a refresh or sleeping tab cannot drift. */
export function focusRemaining(s: FocusSession, now: number): number {
  const until = s.paused_at ? Date.parse(s.paused_at) : now;
  const elapsed = (until - Date.parse(s.started_at)) / 1000 - s.paused_seconds;
  return Math.max(0, s.planned_minutes * 60 - Math.max(0, elapsed));
}
