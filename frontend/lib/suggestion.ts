import { dayKey, minutesBetween, shiftDay, time } from "@/lib/format";
import type { PlanDay, Summary, Task } from "@/types/api";

/** One thing to do now, and why. */
export interface Suggestion {
  taskId: string;
  title: string;
  minutes: number;
  why: string;
}

/**
 * What the plan says comes first. When nothing is left in it, the server's most important task does.
 * Nothing is suggested while a plan still needs a decision, because that comes before any work.
 * The Android app follows the same rules, in Suggestion.kt.
 */
export function suggest(
  day: PlanDay | undefined, next: Task | undefined, hours: Summary["hours"], focusMinutes: number, now: number, timeZone: string,
): Suggestion | null {
  if (!day || day.proposal || day.missed.length) return null;
  const block = day.active?.blocks
    .filter((b) => b.kind === "task" && b.status === "scheduled" && Date.parse(b.ends_at) > now)
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at))
    .find((b) => b.task_id);
  const length = (minutes: number) => Math.max(5, Math.min(minutes, focusMinutes));
  const best = hours.reduce((a, b) => (b.focus_minutes > a.focus_minutes ? b : a), { hour: -1, focus_minutes: 0 });
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone }).format(now));
  const goodHour = best.hour === hour ? " You usually focus best around now." : "";
  if (block?.task_id) {
    const why =
      Date.parse(block.starts_at) <= now
        ? `In your plan until ${time(block.ends_at, timeZone)}.`
        : `Next in your plan, at ${time(block.starts_at, timeZone)}. You can start early.`;
    return { taskId: block.task_id, title: block.title, minutes: length(minutesBetween(block.starts_at, block.ends_at)), why: why + goodHour };
  }
  if (!next) return null;
  return { taskId: next.id, title: next.title, minutes: length(next.estimated_minutes), why: reason(next, now, timeZone) + goodHour };
}

function reason({ deadline, priority }: Task, now: number, timeZone: string): string {
  if (deadline) {
    if (Date.parse(deadline) < now) return "The deadline has passed, so it comes first.";
    const today = dayKey(new Date(now), timeZone);
    const due = dayKey(new Date(deadline), timeZone);
    if (due === today) return `Due today at ${time(deadline, timeZone)}.`;
    if (due === shiftDay(today, 1)) return "Due tomorrow.";
  }
  if (priority === "urgent") return "Urgent priority.";
  return priority === "high" ? "High priority." : "First on your list.";
}
