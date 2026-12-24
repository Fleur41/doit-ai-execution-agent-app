"use client";

import { Check, CircleAlert, Pencil, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Warnings } from "@/components/app/plan-cards";
import { WorkText } from "@/components/app/work";
import { Timeline } from "@/components/app/timeline";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUser } from "@/hooks/use-user";
import { dueLabel, duration, time } from "@/lib/format";
import { useExecution } from "@/services/queries";
import type { Execution, Preview, TaskDraft } from "@/types/api";

const TOOL_LABELS: Record<string, string> = {
  list_tasks: "Looked through your tasks",
  prioritize_tasks: "Ranked your open tasks",
  start_focus_session: "Started a focus session",
  do_work: "Wrote this for you",
  complete_task: "Marked a task as done",
  find_free_time: "Looked for free time",
  send_text: "Prepared a text",
  send_email: "Prepared an email",
  plan_meeting: "Planned a meeting",
  get_productivity_summary: "Checked your progress",
};

export function ExecutionCard({ execution, conversationId }: { execution: Execution; conversationId: string }) {
  const act = useExecution(conversationId);
  const [editing, setEditing] = useState(false);
  const [to, setTo] = useState(execution.preview?.type === "email" && isEmail(execution.preview.to) ? execution.preview.to : "");
  const { preview, status } = execution;

  if (execution.tool === "do_work" && status === "executed" && typeof execution.result?.text === "string") {
    return <WorkText text={execution.result.text} />;
  }
  if (!preview) {
    // Tools that ran immediately leave a one-line receipt.
    const label = TOOL_LABELS[execution.tool] ?? execution.tool.replaceAll("_", " ");
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        {status === "failed" ? <CircleAlert className="size-4 text-warning" /> : <Check className="size-4 text-success" />}
        {status === "failed" ? `Couldn't do this: ${label.toLowerCase()}` : label}
        {execution.tool === "start_focus_session" && status === "executed" && (
          <Link href="/focus" className="font-medium text-primary hover:underline">
            Open timer
          </Link>
        )}
      </p>
    );
  }
  if (status === "rejected") {
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <X className="size-4" /> Declined: {execution.summary}
      </p>
    );
  }
  const link = handOff(preview);
  const google = (preview.type === "email" || preview.type === "meeting") && !!preview.google;
  const invites = preview.type === "meeting" && !!preview.guests?.length;
  if (status === "executed" && execution.result?.google) {
    const { to, link: event } = execution.result;
    return (
      <p className="flex items-center gap-2">
        <Check className="size-5 shrink-0 text-success" />
        <span>{to ? `Sent to ${to}: ${execution.summary}` : `Added to Google Calendar: ${execution.summary}`}</span>
        {typeof event === "string" && event.startsWith("https://") && (
          <a href={event} target="_blank" rel="noreferrer" className="shrink-0 text-sm font-medium text-primary hover:underline">
            Open
          </a>
        )}
      </p>
    );
  }
  if (status === "executed" && link) {
    return (
      <p className="flex items-center gap-2">
        <Check className="size-5 shrink-0 text-success" />
        <span>
          Opened in your {link.app}: {execution.summary}
        </span>
      </p>
    );
  }
  if (status === "executed") {
    return (
      <p className="flex items-center gap-2">
        <Check className="size-5 shrink-0 text-success" />
        <span>Done: {execution.summary}</span>
        <Link
          href={execution.result?.plan ? "/planner" : "/tasks"}
          className="shrink-0 text-sm font-medium text-primary hover:underline"
        >
          {execution.result?.plan ? "Open planner" : "Open tasks"}
        </Link>
      </p>
    );
  }
  const open = status === "proposed" || status === "failed";
  return (
    <section className="panel grid gap-4 p-5" aria-label={execution.summary}>
      <h3 className="font-semibold">{execution.summary}</h3>
      {editing && preview.type === "drafts" ? (
        <DraftEditor
          preview={preview}
          saving={act.isPending}
          onCancel={() => setEditing(false)}
          onSave={(tasks, available_minutes) =>
            act.mutate({ id: execution.id, action: "edit", tasks, available_minutes }, { onSuccess: () => setEditing(false) })
          }
        />
      ) : (
        <>
          <PreviewBody preview={preview} />
          {status === "failed" && (
            <p role="alert" className="text-sm text-destructive">
              {execution.error}
            </p>
          )}
          {open && google && preview.type === "email" && (
            <label className="grid gap-1.5 text-sm font-medium">
              To
              <Input
                type="email"
                maxLength={254}
                placeholder={isEmail(preview.to) ? undefined : `Email address of ${preview.to}`}
                value={to}
                onChange={(e) => setTo(e.target.value.trim())}
              />
            </label>
          )}
          {open && (
            <div className="flex flex-wrap gap-2">
              {google && (
                <Button
                  disabled={act.isPending || (preview.type === "email" && !isEmail(to))}
                  onClick={() => act.mutate({ id: execution.id, action: "approve", google: true, to })}
                >
                  {preview.type === "email"
                    ? act.isPending ? "Sending…" : "Send email"
                    : act.isPending ? "Adding…" : invites ? "Add and send invitations" : "Add to Google Calendar"}
                </Button>
              )}
              {link && (
                <a
                  className={buttonVariants({ variant: google ? "outline" : "default" })}
                  href={link.href}
                  target={link.href.startsWith("https:") ? "_blank" : undefined}
                  rel="noreferrer"
                  onClick={() => act.mutate({ id: execution.id, action: "approve" })}
                >
                  Open in {link.app}
                </a>
              )}
              {!link && <Button
                variant={execution.destructive ? "destructive" : "default"}
                disabled={act.isPending}
                onClick={() => act.mutate({ id: execution.id, action: "approve" })}
              >
                {act.isPending ? "Working…" : status === "failed" ? "Try again" : execution.destructive ? "Delete" : "Approve"}
              </Button>}
              {preview.type === "drafts" && (
                <Button variant="outline" disabled={act.isPending} onClick={() => setEditing(true)}>
                  <Pencil /> Edit
                </Button>
              )}
              <Button
                variant="ghost"
                disabled={act.isPending}
                onClick={() => act.mutate({ id: execution.id, action: "reject" })}
              >
                {execution.destructive ? "Keep it" : "No thanks"}
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function PreviewBody({ preview }: { preview: Preview }) {
  const { timezone } = useUser().preferences;
  switch (preview.type) {
    case "drafts":
      return (
        <>
          <ul className="grid gap-3">
            {preview.tasks.map((t) => (
              <li key={t.ref}>
                <p className="flex items-baseline justify-between gap-3">
                  <span className="font-medium">{t.title}</span>
                  <span className="shrink-0 text-sm text-muted-foreground">
                    {duration(t.estimated_minutes)}
                    {(t.priority === "high" || t.priority === "urgent") && ` · ${t.priority}`}
                  </span>
                </p>
                {t.steps.length > 0 && <p className="text-sm text-muted-foreground">{t.steps.join(" · ")}</p>}
                {t.deadline && <p className="text-sm text-warning">Due {dueLabel(t.deadline, timezone)}</p>}
              </li>
            ))}
          </ul>
          {preview.blocks.length > 0 && (
            <div className="border-t pt-4">
              <Timeline blocks={preview.blocks} />
            </div>
          )}
          <Warnings items={preview.warnings} />
        </>
      );
    case "plan":
      return (
        <>
          <Timeline blocks={preview.plan.blocks} />
          <Warnings items={preview.plan.warnings} />
        </>
      );
    case "task":
      return (
        <p className="text-sm text-muted-foreground">
          {duration(preview.task.estimated_minutes)}, {preview.task.priority} priority
          {preview.task.deadline && `, due ${dueLabel(preview.task.deadline, timezone)}`}
        </p>
      );
    case "changes":
      return (
        <dl className="grid gap-1 text-sm">
          {Object.entries(preview.after).map(([key, value]) => (
            <div key={key} className="flex flex-wrap gap-x-2">
              <dt className="text-muted-foreground">{key.replaceAll("_", " ")}</dt>
              <dd>
                {preview.before[key] != null && typeof preview.before[key] !== "object" && (
                  <s className="mr-2 text-muted-foreground">{show(key, preview.before[key], timezone)}</s>
                )}
                {show(key, value, timezone)}
              </dd>
            </div>
          ))}
        </dl>
      );
    case "text":
      return (
        <>
          <Quote>{preview.message}</Quote>
          {!isPhone(preview.to) && (
            <p className="text-sm text-muted-foreground">
              Choose {preview.to} in your messages app. The DOIT Android app finds contacts and sends for you.
            </p>
          )}
        </>
      );
    case "email":
      return (
        <>
          <p className="font-medium">{preview.subject}</p>
          <Quote>{preview.body}</Quote>
          {preview.blanks.length > 0 && <p className="text-sm text-warning">Fill in before you send: {preview.blanks.join(", ")}</p>}
        </>
      );
    case "meeting":
      return (
        <>
          <p className="font-medium">
            {dueLabel(preview.starts_at, timezone)} to {time(preview.ends_at, timezone)}
          </p>
          {preview.people.length > 0 && <p className="text-sm text-muted-foreground">With {preview.people.join(", ")}</p>}
          {preview.google && !!preview.guests?.length && (
            <p className="text-sm text-muted-foreground">Google will email an invitation to {preview.guests.join(", ")}.</p>
          )}
          {preview.place && <p className="text-sm text-muted-foreground">{preview.place}</p>}
          {preview.agenda && <Quote>{preview.agenda}</Quote>}
          {preview.conflicts.length > 0 && <p className="text-sm text-warning">Overlaps with {preview.conflicts.join(", ")}</p>}
        </>
      );
    case "delete":
      return <p className="text-sm text-muted-foreground">This can&apos;t be undone.</p>;
  }
}

const Quote = ({ children }: { children: string }) => (
  <p className="rounded-2xl bg-secondary p-4 text-sm whitespace-pre-wrap">{children}</p>
);
const isEmail = (to: string) => /^[^@\s,;<>"]+@[^@\s,;<>"]+\.[^@\s,;<>"]+$/.test(to);
const isPhone = (to: string) => /^[+\d][\d\s()-]{2,}$/.test(to);

/** Texts, emails and meetings are finished in the user's own apps, with everything filled in. */
function handOff(preview: Preview): { app: string; href: string } | null {
  const text = encodeURIComponent;
  switch (preview.type) {
    case "text":
      return { app: "messages app", href: `sms:${isPhone(preview.to) ? preview.to.replace(/[^+\d]/g, "") : ""}?&body=${text(preview.message)}` };
    case "email": {
      const to = preview.to.includes("@") ? text(preview.to).replaceAll("%40", "@") : "";
      return { app: "email app", href: `mailto:${to}?subject=${text(preview.subject)}&body=${text(preview.body)}` };
    }
    case "meeting": {
      const stamp = (at: string) => new Date(at).toISOString().replace(/[-:]|\.\d+/g, "");
      const notes = [preview.agenda, preview.people.length ? `With: ${preview.people.join(", ")}` : ""].filter(Boolean).join("\n\n");
      const dates = `${stamp(preview.starts_at)}/${stamp(preview.ends_at)}`;
      const query = new URLSearchParams({ action: "TEMPLATE", text: preview.title, dates, details: notes, location: preview.place });
      return { app: "Google Calendar", href: `https://calendar.google.com/calendar/render?${query}` };
    }
    default:
      return null;
  }
}

function show(key: string, value: unknown, timezone: string): string {
  if (value == null) return "none";
  if (key === "deadline") return dueLabel(String(value), timezone);
  return Array.isArray(value) ? value.join(", ") : String(value).replaceAll("_", " ");
}

interface EditorProps {
  preview: Extract<Preview, { type: "drafts" }>;
  saving: boolean;
  onSave: (tasks: TaskDraft[], availableMinutes: number) => void;
  onCancel: () => void;
}

function DraftEditor({ preview, saving, onSave, onCancel }: EditorProps) {
  const [tasks, setTasks] = useState(preview.tasks);
  const [available, setAvailable] = useState(preview.available_minutes);
  const change = (ref: string, patch: Partial<TaskDraft>) =>
    setTasks((all) => all.map((t) => (t.ref === ref ? { ...t, ...patch } : t)));
  const valid =
    tasks.length > 0 &&
    available >= 10 &&
    available <= 960 &&
    tasks.every((t) => t.title.trim() && t.estimated_minutes >= 5 && t.estimated_minutes <= 480);
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSave(tasks, available);
      }}
    >
      {tasks.map((t) => (
        <div key={t.ref} className="flex items-center gap-2">
          <Input aria-label="Task name" value={t.title} onChange={(e) => change(t.ref, { title: e.target.value })} />
          <Input
            aria-label={`Minutes for ${t.title}`}
            type="number"
            min={5}
            max={480}
            className="w-20 shrink-0"
            value={t.estimated_minutes || ""}
            onChange={(e) => change(t.ref, { estimated_minutes: Number(e.target.value) })}
          />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Remove ${t.title}`}
            onClick={() => setTasks((all) => all.filter((x) => x.ref !== t.ref))}
          >
            <Trash2 />
          </Button>
        </div>
      ))}
      <label className="flex items-center gap-2 text-sm">
        Minutes available
        <Input
          type="number"
          min={10}
          max={960}
          className="w-24"
          value={available || ""}
          onChange={(e) => setAvailable(Number(e.target.value))}
        />
      </label>
      <div className="flex gap-2">
        <Button type="submit" disabled={!valid || saving}>
          Update plan
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
