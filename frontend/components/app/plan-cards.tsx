"use client";

import { CalendarClock, CircleAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { Timeline } from "@/components/app/timeline";
import { Button } from "@/components/ui/button";
import { calendarDay, duration } from "@/lib/format";
import { useDecidePlan, useMarkMissed, useRecover, useStartFocus } from "@/services/queries";
import type { Block, Plan } from "@/types/api";

export function Warnings({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <ul className="grid gap-1 text-sm">
      {items.map((w) => (
        <li key={w} className="flex gap-2">
          <CircleAlert className="mt-0.5 size-4 shrink-0 text-warning" /> {w}
        </li>
      ))}
    </ul>
  );
}

export function ProposalCard({ plan, onDecided }: { plan: Plan; onDecided?: () => void }) {
  const decide = useDecidePlan();
  const act = (action: "approve" | "reject") =>
    decide.mutate(
      { id: plan.id, action },
      {
        onSuccess: () => {
          if (action === "approve") toast.success("Your plan is set.");
          onDecided?.();
        },
      },
    );
  return (
    <section className="panel grid gap-4 border-primary/50 p-5" aria-label="Suggested plan">
      <div>
        <h2 className="text-lg font-semibold">
          Suggested plan for {calendarDay(plan.plan_date, { weekday: "long", day: "numeric", month: "short" })}
        </h2>
        <p className="text-sm text-muted-foreground">
          {plan.reason || `Built for ${duration(plan.available_minutes)}.`} Nothing changes until you approve it.
        </p>
      </div>
      <Timeline blocks={plan.blocks} />
      <Warnings items={plan.warnings} />
      <div className="flex gap-2">
        <Button onClick={() => act("approve")} disabled={decide.isPending}>
          Approve plan
        </Button>
        <Button variant="ghost" onClick={() => act("reject")} disabled={decide.isPending}>
          Dismiss
        </Button>
      </div>
    </section>
  );
}

export function RecoveryBanner({ missed }: { missed: Block[] }) {
  const recover = useRecover();
  const router = useRouter();
  if (!missed.length) return null;
  const titles = [...new Set(missed.map((b) => b.title))];
  return (
    <section className="flex flex-wrap items-center gap-4 rounded-2xl border border-warning/50 bg-warning/10 p-5">
      <CalendarClock className="size-6 text-warning" />
      <div className="min-w-52 flex-1">
        <h2 className="font-semibold">{titles.length === 1 ? `${titles[0]} slipped` : `${titles.length} tasks slipped`}</h2>
        <p className="text-sm text-muted-foreground">
          {titles.length > 1 && `${titles.join(", ")}. `}DOIT can find a new time that fits around the rest.
        </p>
      </div>
      <Button
        disabled={recover.isPending}
        onClick={() =>
          recover.mutate(undefined, { onSuccess: (plan) => router.push(`/planner?day=${plan.plan_date}`) })
        }
      >
        {recover.isPending ? "Finding time…" : "Find a new time"}
      </Button>
    </section>
  );
}

/** The active plan with its two actions: start focusing, or admit it is not going to happen. */
export function LivePlan({ plan, compact }: { plan: Plan; compact?: boolean }) {
  const start = useStartFocus();
  const skip = useMarkMissed();
  const router = useRouter();
  return (
    <Timeline
      blocks={plan.blocks}
      onSkip={compact ? undefined : (b) => b.id && skip.mutate(b.id)}
      onFocus={(b) => start.mutate({ task_id: b.task_id }, { onSuccess: () => router.push("/focus") })}
    />
  );
}
