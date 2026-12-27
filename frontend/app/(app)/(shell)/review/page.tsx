"use client";

import { Check, CircleCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/app/page-header";
import { Warnings } from "@/components/app/plan-cards";
import { Timeline } from "@/components/app/timeline";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { calendarDay, dueLabel, duration } from "@/lib/format";
import { usePlanWeek, useReview, useSaveTask } from "@/services/queries";
import type { Review } from "@/types/api";

const SHOWN = 6;
const dayMonth = { day: "numeric", month: "short" } as const;

export default function ReviewPage() {
  const [weekend, setWeekend] = useState(false);
  const [leaveOut, setLeaveOut] = useState<string[]>([]);
  const { data, error, isFetching, refetch } = useReview(weekend, leaveOut);
  if (!data)
    return error ? (
      <div className="panel mt-6 grid justify-items-start gap-3 p-6">
        <p>{errorMessage(error)}</p>
        <Button onClick={() => refetch()}>Try again</Button>
      </div>
    ) : (
      <Skeleton className="mt-6 h-96 rounded-2xl" />
    );
  return (
    <>
      <PageHeader title="Your week" text={`${calendarDay(data.start, dayMonth)} to ${calendarDay(data.end, dayMonth)}`} />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="grid gap-6">
          <Finished review={data} />
          <SlippedTasks
            review={data}
            leaveOut={leaveOut}
            onToggle={(id) => setLeaveOut((ids) => (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]))}
          />
        </div>
        <Ahead review={data} weekend={weekend} onWeekend={setWeekend} loading={isFetching} />
      </div>
    </>
  );
}

function Finished({ review: r }: { review: Review }) {
  const [all, setAll] = useState(false);
  const count = r.finished.length;
  const rate = r.completion_rate;
  const change = rate === null || r.previous_completion_rate === null ? 0 : Math.round((rate - r.previous_completion_rate) * 100);
  const facts = [
    rate !== null && `${Math.round(rate * 100)}% of what you planned${change > 0 ? `, ${change} points more than the week before` : ""}`,
    r.focus_minutes > 0 && `${duration(r.focus_minutes)} of focus`,
    r.best_day && `Most done on ${calendarDay(r.best_day, { weekday: "long" })}`,
  ].filter(Boolean);
  return (
    <section className="panel grid gap-4 p-6">
      <h2 className="text-xl font-semibold">{count ? `You finished ${count} ${count === 1 ? "task" : "tasks"}` : "No finished tasks this week"}</h2>
      {facts.length > 0 && <p className="text-sm text-muted-foreground">{facts.join(" · ")}</p>}
      {count > 0 && (
        <ul className="grid gap-2">
          {r.finished.slice(0, all ? undefined : SHOWN).map((title, i) => (
            <li key={i} className="flex gap-2.5">
              <Check className="mt-0.5 size-5 shrink-0 text-success" aria-hidden /> <span className="min-w-0 break-words">{title}</span>
            </li>
          ))}
        </ul>
      )}
      {count > SHOWN && !all && (
        <Button variant="ghost" className="justify-self-start" onClick={() => setAll(true)}>
          Show {count - SHOWN} more
        </Button>
      )}
    </section>
  );
}

function SlippedTasks({ review: r, leaveOut, onToggle }: { review: Review; leaveOut: string[]; onToggle: (id: string) => void }) {
  const { timezone } = useUser().preferences;
  const save = useSaveTask();
  if (!r.slipped.length)
    return (
      <section className="panel flex items-center gap-3 p-6">
        <CircleCheck className="size-6 text-success" aria-hidden />
        <p className="font-medium">Nothing left to catch up on.</p>
      </section>
    );
  return (
    <section className="panel grid gap-4 p-6">
      <div>
        <h2 className="text-xl font-semibold">{r.slipped.length === 1 ? "1 task slipped" : `${r.slipped.length} tasks slipped`}</h2>
        <p className="mt-1 text-sm text-muted-foreground">Ticked ones get a new time. Untick what can wait.</p>
      </div>
      <ul className="grid divide-y">
        {r.slipped.map((t) => (
          <li key={t.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
            <label className="flex min-w-0 flex-1 items-center gap-3">
              <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={!leaveOut.includes(t.id)} onChange={() => onToggle(t.id)} />
              <span className="min-w-0">
                <span className="block font-medium break-words">{t.title}</span>
                <span className="block text-sm text-muted-foreground">
                  {t.why === "due" ? "Was due" : "Was planned for"} {dueLabel(t.at, timezone)}
                </span>
              </span>
            </label>
            <Button
              variant="ghost"
              size="sm"
              disabled={save.isPending}
              aria-label={`${t.title} is already done`}
              onClick={() => save.mutate({ id: t.id, data: { status: "completed" } })}
            >
              Already done
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Ahead({ review: r, weekend, onWeekend, loading }: { review: Review; weekend: boolean; onWeekend: (on: boolean) => void; loading: boolean }) {
  const plan = usePlanWeek();
  const planned = new Set(r.blocks.map((b) => b.task_id).filter(Boolean)).size;
  const kept = r.already_planned;
  return (
    <section className="panel grid gap-4 border-primary/50 p-6" aria-busy={loading}>
      <div>
        <h2 className="text-xl font-semibold">The days ahead</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          {planned ? `A time for ${planned} ${planned === 1 ? "task" : "tasks"}. Nothing changes until you approve it.` : r.open === 0 ? "You have no open tasks." : kept === r.open ? "Every open task has a time." : "There is nothing to plan."}
          {planned > 0 && kept > 0 && ` ${kept} more ${kept === 1 ? "keeps its" : "keep their"} time.`}
        </p>
      </div>
      <label className="flex items-center gap-2.5 text-sm">
        <input type="checkbox" className="size-4 accent-primary" checked={weekend} onChange={(e) => onWeekend(e.target.checked)} /> Also plan Saturday and Sunday
      </label>
      {planned > 0 && <Timeline blocks={r.blocks} />}
      <Warnings items={r.warnings} />
      {planned > 0 ? (
        <Button
          className="justify-self-start"
          disabled={plan.isPending || loading}
          onClick={() => plan.mutate({ days: r.days, task_ids: r.task_ids }, { onSuccess: () => toast.success("Your days are planned.") })}
        >
          Approve plan
        </Button>
      ) : (
        <Button variant="outline" className="justify-self-start" nativeButton={false} render={<Link href="/planner" />}>
          Open planner
        </Button>
      )}
    </section>
  );
}
