"use client";

import { cn } from "cn";
import { Pause, Play } from "lucide-react";
import { useEffect, useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { Ring } from "@/components/app/ring";
import { SELECT_CLASS } from "@/components/app/task-dialog";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { focusRemaining } from "@/lib/focus";
import { clock, dueLabel, duration } from "@/lib/format";
import { useActiveFocus, useFocusAction, useFocusHistory, useStartFocus, useSummary, useTasks } from "@/services/queries";
import type { FocusSession } from "@/types/api";

const ROUND = 4; // sessions, with a longer rest after each round
const REASONS = ["Phone", "Someone needed me", "Wandering mind", "Something urgent"];

export default function FocusPage() {
  const { data: session, isPending } = useActiveFocus();
  const done = useSummary(7).data?.today.focus_sessions ?? 0;
  const [breakUntil, setBreakUntil] = useState<number | null>(null);
  if (isPending) return <Skeleton className="mt-6 h-96 rounded-2xl" />;
  if (session) {
    return (
      <Running
        key={session.id}
        session={session}
        done={done}
        onEnd={(rest) => setBreakUntil(rest ? Date.now() + session.break_minutes * 60_000 : null)}
      />
    );
  }
  if (breakUntil) return <Break until={breakUntil} done={done} onDone={() => setBreakUntil(null)} />;
  return <Setup done={done} />;
}

const finished = (count: number) =>
  count ? `${count} ${count === 1 ? "session" : "sessions"} finished today` : "No sessions finished yet today";

/** One dot for each session of the day, in rounds of four. */
function Sessions({ done, label, running = false }: { done: number; label: string; running?: boolean }) {
  return (
    <div className="grid justify-items-center gap-2.5 text-center">
      <div className="flex max-w-40 flex-wrap justify-center gap-2" aria-hidden>
        {Array.from({ length: (Math.floor(done / ROUND) + 1) * ROUND }, (_, i) => {
          const current = running && i === done;
          return <span key={i} className={cn("h-2 w-2 rounded-full bg-muted-foreground/25", i < done && "bg-primary", current && "w-5 bg-chart-4")} />;
        })}
      </div>
      <p className="text-sm text-muted-foreground">{label}</p>
    </div>
  );
}

function Running({ session, done, onEnd }: { session: FocusSession; done: number; onEnd: (rest: boolean) => void }) {
  const now = useNow(500);
  const action = useFocusAction();
  const left = focusRemaining(session, now);
  const paused = !!session.paused_at;
  const over = left <= 0;

  useEffect(() => {
    const previous = document.title;
    document.title = over ? "Time's up · DOIT" : `${clock(left)} · DOIT`;
    return () => {
      document.title = previous;
    };
  }, [left, over]);

  const finish = (body: { complete_task?: boolean; abandon?: boolean }) =>
    action.mutate(
      { id: session.id, action: "finish", body },
      { onSuccess: () => onEnd(!body.abandon && session.break_minutes > 0) },
    );

  return (
    <div className="mx-auto grid max-w-lg justify-items-center gap-8 py-8 text-center">
      <h1 className="text-2xl font-semibold tracking-tight text-balance">{session.task_title ?? "Focus session"}</h1>
      <Ring value={1 - left / (session.planned_minutes * 60)} className="size-72 sm:size-80">
        <p role="timer" className="font-mono text-6xl font-medium tabular-nums">
          {clock(left)}
        </p>
        <p className="mt-1 text-muted-foreground">
          {over ? "Time's up" : paused ? "Paused" : `of ${duration(session.planned_minutes)}`}
        </p>
      </Ring>
      <Sessions
        running
        done={done}
        label={`Session ${done + 1} today${session.break_minutes ? `, then a ${duration(session.break_minutes)} break` : ""}`}
      />
      <div className="flex flex-wrap justify-center gap-2">
        {!over && (
          <Button
            variant="outline"
            size="lg"
            disabled={action.isPending}
            onClick={() => action.mutate({ id: session.id, action: paused ? "resume" : "pause" })}
          >
            {paused ? <Play /> : <Pause />} {paused ? "Resume" : "Pause"}
          </Button>
        )}
        {session.task_id && (
          <Button size="lg" disabled={action.isPending} onClick={() => finish({ complete_task: true })}>
            Task finished
          </Button>
        )}
        {(over || !session.task_id) && (
          <Button
            size="lg"
            variant={session.task_id ? "outline" : "default"}
            disabled={action.isPending}
            onClick={() => finish({})}
          >
            {session.task_id ? "Not finished yet" : "End session"}
          </Button>
        )}
      </div>
      {!over && (
        <div className="grid gap-3">
          <p className="text-sm text-muted-foreground">
            Interrupted? Note it and carry on.
            {session.interruptions.length > 0 && ` ${session.interruptions.length} so far.`}
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            {REASONS.map((reason) => (
              <Button
                key={reason}
                variant="secondary"
                size="sm"
                disabled={action.isPending}
                onClick={() => action.mutate({ id: session.id, action: "interruptions", body: { reason } })}
              >
                {reason}
              </Button>
            ))}
          </div>
          <Button
            variant="link"
            className="text-muted-foreground"
            disabled={action.isPending}
            onClick={() => finish({ abandon: true })}
          >
            Stop early
          </Button>
        </div>
      )}
    </div>
  );
}

function Break({ until, done, onDone }: { until: number; done: number; onDone: () => void }) {
  const left = (until - useNow(500)) / 1000;
  return (
    <div className="mx-auto grid max-w-lg justify-items-center gap-6 py-16 text-center">
      <h1 className="text-2xl font-semibold">{left > 0 ? "Take a break" : "Break's over"}</h1>
      <p className="font-mono text-6xl tabular-nums">{clock(left)}</p>
      <Sessions done={done} label={finished(done)} />
      <p className="text-muted-foreground">Stand up, look away from the screen, drink some water.</p>
      <Button size="lg" onClick={onDone}>
        {left > 0 ? "Skip break" : "Start the next one"}
      </Button>
    </div>
  );
}

function Setup({ done }: { done: number }) {
  const prefs = useUser().preferences;
  const { data: tasks } = useTasks("open");
  const { data: history } = useFocusHistory();
  const { data: week } = useSummary(7);
  const start = useStartFocus();
  const [task, setTask] = useState("");
  const [minutes, setMinutes] = useState(prefs.focus_minutes);
  const [rest, setRest] = useState(prefs.break_minutes);
  const rests = [...new Set([0, 5, 10, 15, prefs.break_minutes])].sort((a, b) => a - b);
  const valid = Number.isInteger(minutes) && minutes >= 1 && minutes <= 180;
  return (
    <>
      <PageHeader title="Focus" text="One task, one timer." />
      <div className="grid items-start gap-6 lg:grid-cols-[1.2fr_1fr]">
        <form
          className="panel grid gap-5 p-6"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid) start.mutate({ task_id: task || null, minutes, break_minutes: rest });
          }}
        >
          <Sessions done={done} label={finished(done)} />
          <Field id="task" label="Task">
            <select id="task" className={SELECT_CLASS} value={task} onChange={(e) => setTask(e.target.value)}>
              <option value="">No specific task</option>
              {tasks?.items.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title}
                </option>
              ))}
            </select>
          </Field>
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">Length</legend>
            <div className="flex flex-wrap items-center gap-2">
              {[15, 25, 50, 90].map((m) => (
                <Button
                  key={m}
                  type="button"
                  variant={minutes === m ? "default" : "outline"}
                  aria-pressed={minutes === m}
                  onClick={() => setMinutes(m)}
                >
                  {m} min
                </Button>
              ))}
              <Input
                type="number"
                min={1}
                max={180}
                aria-label="Custom length in minutes"
                className="w-24"
                value={Number.isNaN(minutes) ? "" : minutes}
                onChange={(e) => setMinutes(e.target.valueAsNumber)}
              />
            </div>
          </fieldset>
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">Break after it</legend>
            <div className="flex flex-wrap items-center gap-2">
              {rests.map((m) => (
                <Button key={m} type="button" variant={rest === m ? "default" : "outline"} aria-pressed={rest === m} onClick={() => setRest(m)}>
                  {m ? `${m} min` : "None"}
                </Button>
              ))}
            </div>
            {done % ROUND === ROUND - 1 && rest < 15 && (
              <p className="text-sm text-muted-foreground">This completes a round of {ROUND}, so a longer break is a good idea.</p>
            )}
          </fieldset>
          <Button type="submit" size="lg" disabled={!valid || start.isPending}>
            <Play /> Start focusing
          </Button>
        </form>
        <section className="panel p-6">
          <h2 className="font-semibold">This week</h2>
          <p className="text-sm text-muted-foreground">
            {week
              ? `${duration(week.focus_minutes)} across ${week.focus_sessions} finished ${week.focus_sessions === 1 ? "session" : "sessions"}, ${week.interruptions} ${week.interruptions === 1 ? "interruption" : "interruptions"}`
              : "Loading…"}
          </p>
          <ul className="mt-4 divide-y">
            {history?.items.map((s) => (
              <li key={s.id} className="flex items-center gap-3 py-2.5 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{s.task_title ?? "Focus session"}</span>
                  <span className="text-muted-foreground">
                    {dueLabel(s.started_at, prefs.timezone)}
                    {s.status === "abandoned" && " · stopped early"}
                  </span>
                </span>
                <span>{duration(s.focused_seconds / 60)}</span>
              </li>
            ))}
            {history?.items.length === 0 && (
              <li className="py-3 text-sm text-muted-foreground">Your sessions will be listed here.</li>
            )}
          </ul>
        </section>
      </div>
    </>
  );
}
