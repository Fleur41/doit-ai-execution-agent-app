"use client";

import { ArrowRight, Loader2, Play, Plus, Volume2, VolumeX } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { LivePlan, ProposalCard, RecoveryBanner } from "@/components/app/plan-cards";
import { Ring } from "@/components/app/ring";
import { TaskDialog } from "@/components/app/task-dialog";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/use-now";
import { fetchBriefing, useSpeaker } from "@/hooks/use-speaker";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { focusRemaining } from "@/lib/focus";
import { clock, dueLabel, duration } from "@/lib/format";
import { handOff } from "@/lib/handoff";
import { useActiveFocus, usePlanDay, useStartFocus, useSummary, useTasks } from "@/services/queries";

export default function DashboardPage() {
  const user = useUser();
  const { timezone } = user.preferences;
  const now = useNow(1000);
  const router = useRouter();
  const { data: plan, isPending } = usePlanDay();
  const { data: summary } = useSummary(7);
  const { data: open } = useTasks("open");
  const { data: focus } = useActiveFocus();
  const start = useStartFocus();
  const [ask, setAsk] = useState("");
  const [adding, setAdding] = useState(false);

  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: timezone }).format(now));
  const greeting = hour < 5 ? "Still up" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const today = summary?.today;
  const next = plan?.active?.blocks.find((b) => b.kind === "task" && b.status === "scheduled" && Date.parse(b.ends_at) > now);
  const deadlines = open?.items.filter((t) => t.deadline).slice(0, 4) ?? [];

  return (
    <div className="grid gap-6 pt-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-3xl font-semibold tracking-tight">
          {greeting}, {user.full_name.split(" ")[0]}
        </h1>
        <Briefing />
      </div>

      <form
        className="panel flex items-center gap-3 p-3"
        onSubmit={(e) => {
          e.preventDefault();
          handOff(ask);
          router.push("/assistant");
        }}
      >
        <span className="orb size-10 shrink-0 rounded-full" aria-hidden />
        <Input
          aria-label="What do you want to get done?"
          placeholder="What do you want to get done, and how long do you have?"
          className="border-0 bg-transparent! text-base shadow-none focus-visible:ring-0"
          maxLength={4000}
          value={ask}
          onChange={(e) => setAsk(e.target.value)}
        />
        <Button type="submit" size="icon" aria-label="Ask the assistant">
          <ArrowRight />
        </Button>
      </form>

      {plan && !plan.proposal && <RecoveryBanner missed={plan.missed} />}

      <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <section className="grid min-w-0 gap-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Today&apos;s plan</h2>
            <Button variant="ghost" size="sm" onClick={() => setAdding(true)}>
              <Plus /> Add task
            </Button>
          </div>
          {isPending && <Skeleton className="h-64 rounded-2xl" />}
          {plan?.proposal && <ProposalCard key={plan.proposal.id} plan={plan.proposal} />}
          {plan?.active && <LivePlan plan={plan.active} />}
          {plan && !plan.active && !plan.proposal && (
            <div className="panel p-8 text-center">
              <p className="font-medium">Your day is open</p>
              <p className="mt-1 text-muted-foreground">
                {open?.total
                  ? `You have ${open.total} open ${open.total === 1 ? "task" : "tasks"} to fit in.`
                  : "Tell DOIT what's on your mind and it will build a plan."}
              </p>
              <Link href={open?.total ? "/planner" : "/assistant"} className={buttonVariants({ className: "mt-4" })}>
                {open?.total ? "Plan my tasks" : "Talk to DOIT"}
              </Link>
            </div>
          )}
        </section>

        <aside className="grid gap-6">
          <section className="panel flex items-center gap-5 p-5">
            <Ring value={today?.completion_rate ?? 0} className="size-24 shrink-0">
              <span className="text-xl font-semibold">{today ? `${today.tasks_completed}/${today.tasks_planned}` : "–"}</span>
            </Ring>
            <div>
              <h2 className="font-semibold">Done today</h2>
              <p className="text-sm text-muted-foreground">
                {today ? Math.max(0, today.tasks_planned - today.tasks_completed) : "–"} left in the plan
                <br />
                {duration(today?.focus_minutes ?? 0)} focused
                <br />
                {summary?.streak_days ?? 0}-day streak
              </p>
            </div>
          </section>

          <section className="panel p-5">
            <h2 className="font-semibold">Focus</h2>
            {focus ? (
              <Link href="/focus" className="mt-2 block">
                <span className="font-mono text-4xl tabular-nums">{clock(focusRemaining(focus, now))}</span>
                <span className="block text-sm text-muted-foreground">{focus.task_title ?? "Focus session"}</span>
              </Link>
            ) : (
              <>
                <p className="mt-1 text-sm text-muted-foreground">{next ? `Next up: ${next.title}` : "No task scheduled right now."}</p>
                <Button
                  className="mt-4 w-full"
                  disabled={start.isPending}
                  onClick={() => start.mutate({ task_id: next?.task_id }, { onSuccess: () => router.push("/focus") })}
                >
                  <Play /> Start {user.preferences.focus_minutes} minutes
                </Button>
              </>
            )}
          </section>

          <section className="panel p-5">
            <h2 className="font-semibold">Deadlines</h2>
            {deadlines.length ? (
              <ul className="mt-2 grid gap-2">
                {deadlines.map((t) => (
                  <li key={t.id} className="text-sm">
                    <span className="block font-medium">{t.title}</span>
                    <span className={Date.parse(t.deadline!) < now ? "text-destructive" : "text-muted-foreground"}>
                      {dueLabel(t.deadline!, timezone, now)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-sm text-muted-foreground">None coming up.</p>
            )}
          </section>
        </aside>
      </div>
      <TaskDialog open={adding} onClose={() => setAdding(false)} />
    </div>
  );
}

/** A progress update that is always shown as text, and spoken when voice is available. */
function Briefing() {
  const { state, speak, stop } = useSpeaker();
  const [text, setText] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const play = async () => {
    setLoading(true);
    try {
      const update = await fetchBriefing();
      setText(update.text);
      setLoading(false);
      await speak(update.text, update.language);
    } catch (e) {
      toast(errorMessage(e));
    } finally {
      setLoading(false);
    }
  };
  const waiting = loading || state === "loading";
  return (
    <div className="flex flex-wrap items-center justify-end gap-3">
      {text && (
        <p role="status" className="max-w-md text-sm text-muted-foreground">
          {text}
        </p>
      )}
      <Button variant="outline" onClick={state === "playing" ? stop : play} disabled={waiting}>
        {waiting ? <Loader2 className="animate-spin" /> : state === "playing" ? <VolumeX /> : <Volume2 />}
        {state === "playing" ? "Stop" : "How am I doing?"}
      </Button>
    </div>
  );
}
