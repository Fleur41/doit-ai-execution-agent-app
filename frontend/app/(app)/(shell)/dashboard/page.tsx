"use client";

import { cn } from "cn";
import {
  ArrowRight,
  Bell,
  CalendarClock,
  CalendarDays,
  Folder,
  Handshake,
  ListTodo,
  Loader2,
  type LucideIcon,
  Plus,
  Sparkles,
  Target,
  Timer,
  Users,
  Volume2,
  VolumeX,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { JoinLink } from "@/components/app/join-link";
import { LivePlan, ProposalCard, RecoveryBanner } from "@/components/app/plan-cards";
import { ProjectBar, ProjectDue, progressText } from "@/components/app/project";
import { Ring } from "@/components/app/ring";
import { SuggestionCard } from "@/components/app/suggestion-card";
import { TaskDialog } from "@/components/app/task-dialog";
import { TaskIcon } from "@/components/app/task-icon";
import { WaitingFor } from "@/components/app/waiting-for";
import { Button, buttonVariants } from "@/components/ui/button";
import { WorkDialog } from "@/components/app/work";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/use-now";
import { fetchBriefing, useSpeaker } from "@/hooks/use-speaker";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { focusRemaining } from "@/lib/focus";
import { calendarDay, clock, dayKey, dueLabel, duration, eventsOn, shiftDay, time } from "@/lib/format";
import { handOff } from "@/lib/handoff";
import { suggest } from "@/lib/suggestion";
import {
  useActiveFocus,
  useCommitments,
  useMeetings,
  useNextTask,
  usePlanDay,
  useProjects,
  useReminders,
  useSaveTask,
  useStartFocus,
  useSummary,
  useTasks,
} from "@/services/queries";
import type { Task } from "@/types/api";

export default function DashboardPage() {
  const user = useUser();
  const { timezone } = user.preferences;
  const now = useNow(1000);
  const router = useRouter();
  const { data: plan, isPending } = usePlanDay();
  const { data: summary } = useSummary(7);
  const { data: open } = useTasks("open");
  const { data: focus } = useActiveFocus();
  const { data: first } = useNextTask();
  const { data: reminders } = useReminders();
  const { data: owed } = useCommitments();
  const { data: projects } = useProjects();
  const start = useStartFocus();
  const [ask, setAsk] = useState("");
  const [adding, setAdding] = useState(false);

  const today = summary?.today;
  const day = dayKey(new Date(now), timezone);
  const next = plan?.active?.blocks.find((b) => b.kind === "task" && b.status === "scheduled" && Date.parse(b.ends_at) > now);
  // `focus` is null when no session runs, and undefined until that is known.
  const suggestion = focus === null && suggest(plan, first, summary?.hours ?? [], user.preferences.focus_minutes, now, timezone);
  const goals = open?.items.filter((t) => t.steps.length > 0).slice(0, 4) ?? [];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 pt-2">
      <div>
        <p className="text-sm font-medium text-muted-foreground">
          {calendarDay(day, { weekday: "long", day: "numeric", month: "long" })}
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
          Hello, {user.full_name.split(" ")[0]}
          <span className="text-accent-gradient block w-fit pb-1">How can I help you today?</span>
        </h1>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Link href="/assistant" className={buttonVariants({ className: "rounded-full px-5" })}>
            <Sparkles /> Ask DOIT
          </Link>
          <Briefing />
          <Button
            variant="outline"
            className="rounded-full"
            disabled={start.isPending}
            onClick={() =>
              focus ? router.push("/focus") : start.mutate({ task_id: next?.task_id }, { onSuccess: () => router.push("/focus") })
            }
          >
            <Timer />
            {focus ? (
              <span className="font-mono tabular-nums">{clock(focusRemaining(focus, now))}</span>
            ) : (
              `Focus for ${user.preferences.focus_minutes} min`
            )}
          </Button>
          <Button variant="outline" className="rounded-full" onClick={() => setAdding(true)}>
            <Plus /> Add task
          </Button>
        </div>
      </div>

      <form
        className="panel flex items-center gap-3 rounded-full p-2 pl-3"
        onSubmit={(e) => {
          e.preventDefault();
          handOff({ text: ask });
          router.push("/assistant");
        }}
      >
        <Sparkles className="ml-2 size-5 shrink-0 text-primary" aria-hidden />
        <Input
          aria-label="What do you want to get done?"
          placeholder="What do you want to get done, and how long do you have?"
          className="border-0 bg-transparent! text-base shadow-none focus-visible:ring-0"
          maxLength={4000}
          value={ask}
          onChange={(e) => setAsk(e.target.value)}
        />
        <Button type="submit" size="icon" className="rounded-full" aria-label="Ask the assistant">
          <ArrowRight />
        </Button>
      </form>

      {plan && !plan.proposal && <RecoveryBanner missed={plan.missed} />}
      {suggestion && <SuggestionCard suggestion={suggestion} />}

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid min-w-0 gap-6">
          <Card icon={CalendarClock} title="Today's plan" href="/planner" link="Open planner">
            {isPending && <Skeleton className="h-64 rounded-2xl" />}
            {plan?.proposal && <ProposalCard key={plan.proposal.id} plan={plan.proposal} />}
            {plan?.active && <LivePlan plan={plan.active} />}
            {plan && !plan.active && !plan.proposal && (
              <div className="rounded-2xl bg-secondary p-8 text-center">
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
          </Card>
          <Card icon={ListTodo} title="My tasks" href="/tasks" link="See all">
            <TaskGroups tasks={open?.items ?? []} now={now} timezone={timezone} />
          </Card>
          {!!owed?.length && (
            <Card icon={Handshake} title="Waiting for others">
              <WaitingFor items={owed} now={now} timezone={timezone} />
            </Card>
          )}
          {!!projects?.length && (
            <Card icon={Folder} title="Projects" href="/projects" link="See all">
              <ul className="grid gap-4 sm:grid-cols-2">
                {projects.slice(0, 4).map((p) => (
                  <li key={p.id}>
                    <Link href={`/tasks?project=${p.id}`} className="grid gap-2 rounded-2xl bg-secondary p-4 hover:bg-accent">
                      <span className="flex items-baseline justify-between gap-2">
                        <span className="truncate font-medium">{p.name}</span>
                        <ProjectDue project={p} now={now} />
                      </span>
                      <ProjectBar project={p} />
                      <span className="text-sm text-muted-foreground">{progressText(p)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {goals.length > 0 && (
            <Card icon={Target} title="My goals">
              <ul className="grid gap-4">
                {goals.map((t) => {
                  const done = t.steps.filter((s) => s.is_done).length;
                  return (
                    <li key={t.id} className="flex items-center gap-4">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{t.title}</span>
                        <span className="text-sm text-muted-foreground">
                          {done} of {t.steps.length} steps
                        </span>
                      </span>
                      <span className="h-2 w-24 overflow-hidden rounded-full bg-muted sm:w-36" aria-hidden>
                        <span className="fill-accent-gradient block h-full rounded-full" style={{ width: `${(done / t.steps.length) * 100}%` }} />
                      </span>
                      <span className="w-10 text-right text-sm font-medium tabular-nums">{Math.round((done / t.steps.length) * 100)}%</span>
                    </li>
                  );
                })}
              </ul>
            </Card>
          )}
        </div>

        <aside className="grid min-w-0 gap-6">
          <section className="flex items-center gap-5 rounded-3xl bg-[linear-gradient(135deg,oklch(0.29_0.13_298),oklch(0.18_0.05_298))] p-5 text-white">
            <Ring value={today?.completion_rate ?? 0} className="size-28 shrink-0 [&_circle:first-of-type]:stroke-white/12">
              <span className="text-2xl font-semibold">{today ? `${today.tasks_completed}/${today.tasks_planned}` : "–"}</span>
            </Ring>
            <div>
              <h2 className="text-lg font-semibold">Done today</h2>
              <p className="mt-1 text-sm text-white/80">
                {duration(today?.focus_minutes ?? 0)} focused
                <br />
                {summary?.streak_days ?? 0}-day streak
                <br />
                {summary?.tasks_completed ?? 0} done this week
              </p>
            </div>
          </section>

          <Card icon={CalendarDays} title="Calendar">
            <nav aria-label="This week" className="grid grid-cols-7 gap-1">
              {Array.from({ length: 7 }, (_, i) => shiftDay(day, i - 3)).map((d) => (
                <Link
                  key={d}
                  href={`/planner?day=${d}`}
                  aria-label={calendarDay(d, { weekday: "long", day: "numeric", month: "long" })}
                  aria-current={d === day ? "date" : undefined}
                  className={cn("grid justify-items-center rounded-xl py-2 hover:bg-muted", d === day && "fill-accent-gradient text-white")}
                >
                  <span className={cn("text-xs", d !== day && "text-muted-foreground")}>{calendarDay(d, { weekday: "short" })}</span>
                  <span className="font-semibold">{calendarDay(d, { day: "numeric" })}</span>
                </Link>
              ))}
            </nav>
            <div className="rounded-2xl bg-secondary p-4">
              {next ? (
                <>
                  <p className="font-medium">{next.title}</p>
                  <p className="text-sm text-muted-foreground">
                    Today, {time(next.starts_at, timezone)} to {time(next.ends_at, timezone)}
                  </p>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">Nothing else scheduled today.</p>
              )}
            </div>
          </Card>

          <MeetingsToday now={now} timezone={timezone} />

          <Card icon={Bell} title="Reminders">
            {reminders?.items.length ? (
              <ul className="grid gap-3">
                {reminders.items.slice(0, 3).map((r) => (
                  <li key={r.id} className="text-sm">
                    <span className="block font-medium">{r.title}</span>
                    <span className="text-muted-foreground">{r.body}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">Nothing yet. Reminders about your plan appear here.</p>
            )}
          </Card>
        </aside>
      </div>
      <TaskDialog open={adding} onClose={() => setAdding(false)} />
    </div>
  );
}

/** Shown once Google Calendar is connected. */
function MeetingsToday({ now, timezone }: { now: number; timezone: string }) {
  const { data: events } = useMeetings();
  if (!events) return null;
  const day = dayKey(new Date(now), timezone);
  const today = eventsOn(events, day, timezone);
  return (
    <Card icon={Users} title="Meetings today">
      {today.length ? (
        <ul className="grid gap-3">
          {today.map((e) => (
            <li key={e.title + e.starts_at} className="flex gap-3 text-sm">
              <span className="w-20 shrink-0 text-muted-foreground">{e.all_day ? "All day" : time(e.starts_at, timezone)}</span>
              <span className={cn("min-w-0 flex-1 font-medium", Date.parse(e.ends_at) < now && "text-muted-foreground")}>{e.title}</span>
              {Date.parse(e.ends_at) > now && <JoinLink link={e.link} title={e.title} />}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">No meetings today.</p>
      )}
    </Card>
  );
}

interface CardProps {
  icon: LucideIcon;
  title: string;
  href?: string;
  link?: string;
  children: React.ReactNode;
}
function Card({ icon: Icon, title, href, link, children }: CardProps) {
  return (
    <section className="panel grid min-w-0 grid-cols-[minmax(0,1fr)] gap-4 p-5">
      <div className="flex items-center gap-2">
        <Icon className="size-5 text-primary" />
        <h2 className="text-lg font-semibold">{title}</h2>
        {href && (
          <Link href={href} className="ml-auto text-sm font-medium text-primary hover:underline">
            {link}
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

const PRIORITY = {
  urgent: "bg-destructive/12 text-destructive",
  high: "bg-destructive/12 text-destructive",
  medium: "bg-warning/15 text-warning",
  low: "bg-success/12 text-success",
};

/** Open tasks in three groups: started, due within two days, and everything else. */
function TaskGroups({ tasks, now, timezone }: { tasks: Task[]; now: number; timezone: string }) {
  const save = useSaveTask();
  const [working, setWorking] = useState<Task | null>(null);
  const soon = (t: Task) => !!t.deadline && Date.parse(t.deadline) < now + 2 * 86_400_000;
  const started = tasks.filter((t) => t.status === "in_progress");
  const waiting = tasks.filter((t) => t.status !== "in_progress");
  const groups = [
    { name: "In progress", tone: "bg-[oklch(0.9_0.06_185)] text-[oklch(0.35_0.08_190)]", items: started },
    { name: "Due soon", tone: "bg-[oklch(0.92_0.07_75)] text-[oklch(0.4_0.09_60)]", items: waiting.filter(soon) },
    { name: "To do", tone: "bg-muted text-foreground", items: waiting.filter((t) => !soon(t)) },
  ].filter((g) => g.items.length);
  if (!groups.length) return <p className="text-sm text-muted-foreground">Nothing to do. Add a task, or tell DOIT what&apos;s on your mind.</p>;
  return (
    <>
      {working && <WorkDialog key={working.id} task={working} onClose={() => setWorking(null)} />}
      {groups.map((g) => (
        <div key={g.name}>
          <h3 className="flex items-center gap-2 text-sm text-muted-foreground">
            <span className={cn("rounded-md px-2 py-0.5 font-medium", g.tone)}>{g.name}</span>
            {g.items.length} {g.items.length === 1 ? "task" : "tasks"}
          </h3>
          <ul className="mt-1 divide-y">
            {g.items.slice(0, 5).map((t) => (
              <li key={t.id} className="flex items-center gap-3 py-3">
                <Checkbox
                  className="size-5 rounded-full"
                  checked={false}
                  disabled={save.isPending}
                  onCheckedChange={() => save.mutate({ id: t.id, data: { status: "completed" } })}
                  aria-label={`Complete ${t.title}`}
                />
                <span className="hidden size-9 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground sm:grid" aria-hidden>
                  <TaskIcon task={t} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{t.title}</span>
                  {t.deadline && (
                    <span className={cn("text-sm", Date.parse(t.deadline) < now ? "text-destructive" : "text-muted-foreground")}>
                      {dueLabel(t.deadline, timezone, now)}
                    </span>
                  )}
                </span>
                <span className={cn("rounded-md px-2 py-0.5 text-xs font-medium capitalize", PRIORITY[t.priority])}>{t.priority}</span>
                <span className="hidden w-14 text-right text-sm text-muted-foreground sm:block">{duration(t.estimated_minutes)}</span>
                <Button variant="outline" size="sm" aria-label={`${t.output ? "See work for" : "Do"} ${t.title}`} onClick={() => setWorking(t)}>
                  <Sparkles /> <span className="hidden sm:inline">{t.output ? "See work" : "Do it for me"}</span>
                </Button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </>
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
    <>
      <Button variant="outline" className="rounded-full" onClick={state === "playing" ? stop : play} disabled={waiting}>
        {waiting ? <Loader2 className="animate-spin" /> : state === "playing" ? <VolumeX /> : <Volume2 />}
        {state === "playing" ? "Stop" : "How am I doing?"}
      </Button>
      {text && (
        <p role="status" className="order-last w-full max-w-2xl pt-1 text-sm text-muted-foreground">
          {text}
        </p>
      )}
    </>
  );
}
