"use client";

import { Button } from "@/components/ui/button";
import { dayKey, fromLocalInput, shiftDay } from "@/lib/format";
import { useRemoveReminder, useSnooze } from "@/services/queries";
import type { Reminder } from "@/types/api";

/** Hides a reminder until later, or for good. */
export function ReminderActions({ reminder, timezone }: { reminder: Reminder; timezone: string }) {
  const snooze = useSnooze();
  const remove = useRemoveReminder();
  const busy = snooze.isPending || remove.isPending;
  const later: [string, () => string][] = [
    ["10 min", () => new Date(Date.now() + 10 * 60_000).toISOString()],
    ["1 hour", () => new Date(Date.now() + 60 * 60_000).toISOString()],
    ["Tomorrow", () => fromLocalInput(`${shiftDay(dayKey(new Date(), timezone), 1)}T09:00`, timezone)],
  ];
  return (
    <span className="mt-1.5 flex flex-wrap gap-1">
      {later.map(([label, until]) => (
        <Button
          key={label}
          variant="secondary"
          size="sm"
          className="h-7 px-2.5 text-xs"
          disabled={busy}
          aria-label={`Remind me again: ${label}, ${reminder.title}`}
          onClick={() => snooze.mutate({ id: reminder.id, until: until() })}
        >
          {label}
        </Button>
      ))}
      <Button
        variant="ghost"
        size="sm"
        className="h-7 px-2.5 text-xs text-muted-foreground"
        disabled={busy}
        aria-label={`Remove ${reminder.title}`}
        onClick={() => remove.mutate(reminder.id)}
      >
        Remove
      </Button>
    </span>
  );
}
