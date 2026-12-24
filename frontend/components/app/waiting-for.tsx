"use client";

import { Check, Loader2, MessageCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { dueLabel } from "@/lib/format";
import { useNudge, useTickOff } from "@/services/queries";
import type { Commitment } from "@/types/api";

/** What other people promised, the most urgent first. */
export function WaitingFor({ items, now, timezone }: { items: Commitment[]; now: number; timezone: string }) {
  const tick = useTickOff();
  const nudge = useNudge();
  const router = useRouter();
  const done = (c: Commitment) =>
    tick.mutate(
      { id: c.id, done: true },
      {
        onSuccess: () =>
          toast(`Ticked off: ${c.what}`, { action: { label: "Undo", onClick: () => tick.mutate({ id: c.id, done: false }) } }),
      },
    );
  return (
    <ul className="divide-y">
      {items.map((c) => {
        const late = !!c.due_at && Date.parse(c.due_at) < now;
        const writing = nudge.isPending && nudge.variables === c.id;
        return (
          <li key={c.id} className="flex flex-wrap items-center gap-3 py-3">
            <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-secondary font-semibold text-primary">
              {c.person.charAt(0).toUpperCase()}
            </span>
            <span className="min-w-48 flex-1">
              <span className="block font-medium">
                {c.person}: {c.what}
              </span>
              <span className={late ? "text-sm text-destructive" : "text-sm text-muted-foreground"}>
                {c.due_at ? `${late ? "Was due" : "Due"} ${dueLabel(c.due_at, timezone, now)}` : "No date was said"}
              </span>
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={nudge.isPending}
              aria-label={`Remind ${c.person}: ${c.what}`}
              onClick={() => nudge.mutate(c.id, { onSuccess: (m) => router.push(`/assistant?conversation=${m.conversation_id}`) })}
            >
              {writing ? <Loader2 className="animate-spin" /> : <MessageCircle />} Remind
            </Button>
            <Button variant="outline" size="sm" disabled={tick.isPending} aria-label={`Done: ${c.what}`} onClick={() => done(c)}>
              <Check /> Done
            </Button>
          </li>
        );
      })}
    </ul>
  );
}
