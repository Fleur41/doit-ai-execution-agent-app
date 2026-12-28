"use client";

import { Check, CircleAlert, Folder, Pencil, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Warnings } from "@/components/app/plan-cards";
import { WorkText } from "@/components/app/work";
import { PageLink } from "@/components/app/page-link";
import { Timeline } from "@/components/app/timeline";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useUser } from "@/hooks/use-user";
import { draftDue, dueLabel, duration, fromLocalInput, time, toLocalInput } from "@/lib/format";
import { repeatLabel } from "@/lib/repeat";
import { useExecution, useProjects } from "@/services/queries";
import type { Execution, Plan, Preview, Source, TaskDraft } from "@/types/api";

const TOOL_LABELS: Record<string, string> = {
  list_tasks: "Looked through your tasks",
  prioritize_tasks: "Ranked your open tasks",
  start_focus_session: "Started a focus session",
  do_work: "Wrote this for you",
  complete_task: "Marked a task as done",
  find_free_time: "Looked for free time",
  send_text: "Prepared a text",
  send_email: "Prepared an email",
  send_in_app: "Prepared a message",
  open_app: "Opened an app",
  record_meeting: "Offered to record the meeting",
  read_minutes: "Read the minutes",
  plan_meeting: "Planned a meeting",
  move_meeting: "Moved a meeting",
  cancel_meeting: "Cancelled a meeting",
  update_task: "Changed a task",
  research: "Looked it up",
  read_document: "Looked in your document",
  get_productivity_summary: "Checked your progress",
};

/** How the server begins the description of a task that was promised in a meeting or written on a photo or in a document. */
const QUOTE = /^From the (meeting|photo|document): /;

export function ExecutionCard({ execution, conversationId }: { execution: Execution; conversationId: string }) {
  const act = useExecution(conversationId);
  const [editing, setEditing] = useState(false);
  const [to, setTo] = useState(execution.preview?.type === "email" && isEmail(execution.preview.to) ? execution.preview.to : "");
  const { preview, status } = execution;

  if (["do_work", "research"].includes(execution.tool) && status === "executed" && typeof execution.result?.text === "string") {
    const sources = (execution.result.sources ?? []) as Source[];
    return <WorkText text={execution.result.text} sources={sources.filter((s) => /^https?:\/\//.test(s.url))} />;
  }
  if (execution.result?.questions) return null; // the reply asks them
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
  const phoneOnly = preview.type === "open_app" || preview.type === "app_message";
  const google = (preview.type === "email" || preview.type === "meeting") && !!preview.google;
  const invites = preview.type === "meeting" && !!preview.guests?.length;
  if (status === "executed" && execution.result?.google) {
    const { to, link: event } = execution.result;
    return (
      <p className="flex items-center gap-2">
        <Check className="size-5 shrink-0 text-success" />
        <span>
          {to ? `Sent to ${to}` : preview.type === "meeting" ? "Added to Google Calendar" : "Done"}: {execution.summary}
        </span>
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
          {preview.type === "open_app" || preview.type === "record" ? execution.summary : `Opened in ${link.app}: ${execution.summary}`}
        </span>
      </p>
    );
  }
  if (status === "executed") {
    const plan = execution.result?.plan as Plan | undefined;
    return (
      <p className="flex items-center gap-2">
        <Check className="size-5 shrink-0 text-success" />
        <span>Done: {execution.summary}</span>
        <Link
          href={plan ? `/planner?day=${plan.plan_date}` : "/tasks"}
          className="shrink-0 text-sm font-medium text-primary hover:underline"
        >
          {plan ? "Open planner" : "Open tasks"}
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
          onSave={(tasks, available_minutes, project) =>
            act.mutate({ id: execution.id, action: "edit", tasks, available_minutes, project }, { onSuccess: () => setEditing(false) })
          }
        />
      ) : editing && preview.type === "app_message" ? (
        <MessageEditor
          preview={preview}
          saving={act.isPending}
          onCancel={() => setEditing(false)}
          onSave={(dates, message) =>
            act.mutate({ id: execution.id, action: "edit-message", dates, message }, { onSuccess: () => setEditing(false) })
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
                  onClick={() => {
                    // Only WhatsApp takes a message from a link. For other apps it is ready to paste.
                    if (preview.type === "app_message" && !isWhatsApp(preview.app)) {
                      navigator.clipboard.writeText(preview.message).then(() => toast.success("Message copied. Paste it there."), () => {});
                    }
                    act.mutate({ id: execution.id, action: "approve" });
                  }}
                >
                  {preview.type === "record" ? "Go to the recorder" : preview.type === "open_app" ? `Open ${link.app}` : `Open in ${link.app}`}
                </a>
              )}
              {!link && phoneOnly && (
                <p className="w-full text-sm text-muted-foreground">Do this in the DOIT app on your phone.</p>
              )}
              {!link && !phoneOnly && <Button
                variant={execution.destructive ? "destructive" : "default"}
                disabled={act.isPending}
                onClick={() => act.mutate({ id: execution.id, action: "approve" })}
              >
                {act.isPending ? "Working…" : status === "failed" ? "Try again" : confirmLabel(execution)}
              </Button>}
              {(preview.type === "drafts" || (preview.type === "app_message" && preview.editable && status === "proposed")) && (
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

function confirmLabel({ preview, destructive }: Execution): string {
  if (preview?.type === "meeting_cancel") return preview.mine ? "Cancel the meeting" : "Remove it";
  if (preview?.type === "meeting_move") return preview.guests ? "Move and tell the guests" : "Move it";
  return destructive ? "Delete" : "Approve";
}

const guestsHear = (guests: number, what: string) =>
  guests > 0 && (
    <p className="text-sm text-muted-foreground">
      Google will tell the {guests === 1 ? "guest" : `${guests} guests`} {what}.
    </p>
  );

function PreviewBody({ preview }: { preview: Preview }) {
  const { timezone } = useUser().preferences;
  switch (preview.type) {
    case "drafts":
      return (
        <>
          <IntoProject name={preview.project} />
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
                {QUOTE.test(t.description) && <p className="border-l-2 border-primary/40 pl-2 text-sm italic">{t.description.replace(QUOTE, "")}</p>}
                {t.steps.length > 0 && <p className="text-sm text-muted-foreground">{t.steps.join(" · ")}</p>}
                <Due deadline={t.deadline} words={t.due_words} />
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
    case "days":
      return (
        <>
          <Timeline blocks={preview.blocks} />
          <Warnings items={preview.warnings} />
        </>
      );
    case "task":
      return (
        <>
          <IntoProject name={preview.project} />
          <p className="text-sm text-muted-foreground">
            {duration(preview.task.estimated_minutes)}, {preview.task.priority} priority
            {preview.task.deadline && `, due ${dueLabel(preview.task.deadline, timezone)}`}
            {preview.task.remind_at && `, reminder ${dueLabel(preview.task.remind_at, timezone)}`}
            {preview.task.repeat && `, ${repeatLabel(preview.task.repeat).replace(/^[EW]/, (first) => first.toLowerCase())}`}
          </p>
          {preview.task.link && <PageLink url={preview.task.link} />}
        </>
      );
    case "changes":
      return (
        <dl className="grid gap-1 text-sm">
          {Object.entries(preview.after).map(([key, value]) => (
            <div key={key} className="flex flex-wrap gap-x-2">
              <dt className="text-muted-foreground">{key === "remind_at" ? "reminder" : key.replaceAll("_", " ")}</dt>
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
    case "app_message":
      return (
        <>
          <Quote>{preview.message}</Quote>
          {preview.dates?.filter((d) => d.deadline || d.due_words).map((d, i) => (
            <div key={i}>
              <p className="text-sm font-medium">{d.what}</p>
              <Due deadline={d.deadline} words={d.due_words} />
            </div>
          ))}
          <p className="text-sm text-muted-foreground">
            {international(preview.to) && isWhatsApp(preview.app)
              ? "It opens with the message filled in. You tap Send there."
              : `Choose ${preview.to || "who gets it"} in ${preview.app}, then tap Send there.`}
          </p>
        </>
      );
    case "open_app":
      return null;
    case "record":
      return <p className="text-sm text-muted-foreground">DOIT records what is said and writes the minutes. Tell everyone that you are recording.</p>;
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
    case "meeting_move":
      return (
        <>
          <p className="font-medium">
            <s className="mr-2 font-normal text-muted-foreground">
              {dueLabel(preview.before.starts_at, timezone)} to {time(preview.before.ends_at, timezone)}
            </s>
            {dueLabel(preview.starts_at, timezone)} to {time(preview.ends_at, timezone)}
          </p>
          {guestsHear(preview.guests, "about the new time")}
          {preview.conflicts.length > 0 && <p className="text-sm text-warning">Overlaps with {preview.conflicts.join(", ")}</p>}
        </>
      );
    case "meeting_cancel":
      return (
        <>
          <p className="font-medium">{preview.all_day ? "All day" : `${dueLabel(preview.starts_at, timezone)} to ${time(preview.ends_at, timezone)}`}</p>
          {preview.mine ? guestsHear(preview.guests, "that it is cancelled") : <p className="text-sm text-muted-foreground">Someone else planned it, so it only leaves your calendar.</p>}
        </>
      );
    case "delete":
      return <p className="text-sm text-muted-foreground">This can&apos;t be undone.</p>;
  }
}

const IntoProject = ({ name }: { name?: string }) =>
  name ? (
    <p className="flex items-center gap-2 text-sm">
      <Folder className="size-4 text-primary" /> Project: <span className="font-medium">{name}</span>
    </p>
  ) : null;
function Due({ deadline, words }: { deadline: string | null; words?: string }) {
  const { timezone } = useUser().preferences;
  const label = draftDue(deadline, words, timezone);
  return label && <p className="text-sm text-warning">{label}</p>;
}
const Quote = ({ children }: { children: string }) => (
  <p className="max-h-80 overflow-y-auto rounded-2xl bg-secondary p-4 text-sm whitespace-pre-wrap">{children}</p>
);
const isEmail = (to: string) => /^[^@\s,;<>"]+@[^@\s,;<>"]+\.[^@\s,;<>"]+$/.test(to);
const isPhone = (to: string) => /^[+\d][\d\s()-]{2,}$/.test(to);

const isWhatsApp = (app: string) => /^whats ?app\b/i.test(app);
/** WhatsApp links need the country code. Returns the digits, or nothing when it is missing. */
const international = (to: string) => (isPhone(to) && /^(\+|00)/.test(to) ? to.replace(/\D/g, "").replace(/^00/, "") : "");
const SITES: Record<string, string> = {
  whatsapp: "https://web.whatsapp.com",
  telegram: "https://web.telegram.org",
  slack: "https://app.slack.com",
  messenger: "https://www.messenger.com",
  instagram: "https://www.instagram.com",
  facebook: "https://www.facebook.com",
  linkedin: "https://www.linkedin.com",
  x: "https://x.com",
  youtube: "https://www.youtube.com",
  spotify: "https://open.spotify.com",
  gmail: "https://mail.google.com",
  "google calendar": "https://calendar.google.com",
  "google maps": "https://maps.google.com",
  "google meet": "https://meet.google.com",
  zoom: "https://app.zoom.us/wc",
  "microsoft teams": "https://teams.microsoft.com",
};

/** Texts, emails and meetings are finished in the user's own apps, with everything filled in. */
function handOff(preview: Preview): { app: string; href: string } | null {
  const text = encodeURIComponent;
  switch (preview.type) {
    case "text":
      return { app: "your messages app", href: `sms:${isPhone(preview.to) ? preview.to.replace(/[^+\d]/g, "") : ""}?&body=${text(preview.message)}` };
    case "app_message": {
      if (isWhatsApp(preview.app)) return { app: "WhatsApp", href: `https://wa.me/${international(preview.to)}?text=${text(preview.message)}` };
      const site = SITES[preview.app.toLowerCase()];
      return site ? { app: preview.app, href: site } : null;
    }
    case "open_app": {
      const site = SITES[preview.app.toLowerCase()];
      return site ? { app: preview.app, href: site } : null;
    }
    case "record":
      return { app: "the recorder", href: `/meetings?title=${text(preview.title)}` };
    case "email": {
      const to = preview.to.includes("@") ? text(preview.to).replaceAll("%40", "@") : "";
      return { app: "your email app", href: `mailto:${to}?subject=${text(preview.subject)}&body=${text(preview.body)}` };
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
  if (key === "repeat") return repeatLabel(String(value));
  if (key === "deadline" || key === "remind_at") return dueLabel(String(value), timezone);
  return Array.isArray(value) ? value.join(", ") : String(value).replaceAll("_", " ");
}

interface EditorProps {
  preview: Extract<Preview, { type: "drafts" }>;
  saving: boolean;
  onSave: (tasks: TaskDraft[], availableMinutes: number, project: string) => void;
  onCancel: () => void;
}

function DraftEditor({ preview, saving, onSave, onCancel }: EditorProps) {
  const [tasks, setTasks] = useState(preview.tasks);
  const { data: projects = [] } = useProjects();
  const [now] = useState(Date.now);
  const [available, setAvailable] = useState(preview.available_minutes);
  const [project, setProject] = useState(preview.project ?? "");
  const change = (ref: string, patch: Partial<TaskDraft>) =>
    setTasks((all) => all.map((t) => (t.ref === ref ? { ...t, ...patch } : t)));
  const passed = (t: TaskDraft) => hasPassed(t.deadline, preview.tasks.find((x) => x.ref === t.ref)?.deadline, now);
  const valid =
    tasks.length > 0 &&
    !tasks.some(passed) &&
    available >= 10 &&
    available <= 960 &&
    tasks.every((t) => t.title.trim() && t.estimated_minutes >= 5 && t.estimated_minutes <= 480);
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSave(tasks, available, project.trim());
      }}
    >
      {tasks.map((t) => (
        <div key={t.ref} className="grid gap-2 border-b pb-3">
        <div className="flex items-center gap-2">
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
        <DueField
          title={t.title}
          deadline={t.deadline}
          words={t.due_words}
          now={now}
          passed={passed(t)}
          onChange={(deadline) => change(t.ref, { deadline })}
        />
        </div>
      ))}
      <label className="grid gap-1.5 text-sm">
        Project (optional)
        <Input list="projects" maxLength={80} placeholder="Leave empty for no project" value={project} onChange={(e) => setProject(e.target.value)} />
        <datalist id="projects">{projects.map((p) => <option key={p.id} value={p.name} />)}</datalist>
      </label>
      <label className="flex items-center gap-2 text-sm">
        {(preview.days ?? 1) > 1 ? "Minutes available each day" : "Minutes available"}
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

/** A deadline the user chose that is already over. */
const hasPassed = (deadline: string | null, before: string | null | undefined, now: number) =>
  !!deadline && Date.parse(deadline) <= now && deadline !== before;

interface DueFieldProps {
  title: string;
  deadline: string | null;
  words?: string;
  now: number;
  passed: boolean;
  onChange: (deadline: string | null) => void;
}

function DueField({ title, deadline, words, now, passed, onChange }: DueFieldProps) {
  const { timezone } = useUser().preferences;
  return (
    <label className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      Due
      <Input
        aria-label={`Deadline for ${title}`}
        type="datetime-local"
        className="w-auto"
        min={toLocalInput(new Date(now).toISOString(), timezone)}
        defaultValue={deadline ? toLocalInput(deadline, timezone) : ""}
        onChange={(e) => {
          const { value, validity } = e.target;
          // Half a date reads as empty. Only a cleared field means no deadline.
          if (!validity.badInput) onChange(value ? fromLocalInput(value, timezone) : null);
        }}
      />
      {words && <span className="text-muted-foreground">Said: “{words}”</span>}
      {passed && <span role="alert" className="text-destructive">This has already passed.</span>}
    </label>
  );
}

interface MessageEditorProps {
  preview: Extract<Preview, { type: "app_message" }>;
  saving: boolean;
  /** `message` is null when the user did not touch the text: with other dates, it is then written again. */
  onSave: (dates: (string | null)[], message: string | null) => void;
  onCancel: () => void;
}

function MessageEditor({ preview, saving, onSave, onCancel }: MessageEditorProps) {
  const before = preview.dates ?? [];
  const [now] = useState(Date.now);
  const [dates, setDates] = useState(before.map((d) => d.deadline));
  const [message, setMessage] = useState(preview.message);
  const passed = (i: number) => hasPassed(dates[i], before[i].deadline, now);
  const own = message.trim() !== preview.message.trim();
  const moved = dates.some((d, i) => d !== before[i].deadline);
  const valid = !!message.trim() && !dates.some((_, i) => passed(i));
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSave(dates, own ? message.trim() : null);
      }}
    >
      {before.map((d, i) => (
        <div key={i} className="grid gap-2 border-b pb-3">
          <p className="text-sm font-medium">{d.what}</p>
          <DueField
            title={d.what}
            deadline={dates[i]}
            words={d.due_words}
            now={now}
            passed={passed(i)}
            onChange={(deadline) => setDates((all) => all.map((x, n) => (n === i ? deadline : x)))}
          />
        </div>
      ))}
      <label className="grid gap-1.5 text-sm">
        Message
        <Textarea maxLength={2000} value={message} onChange={(e) => setMessage(e.target.value)} />
      </label>
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {messageHint(own, moved)}
      </p>
      <div className="flex gap-2">
        <Button type="submit" disabled={!valid || saving || (!own && !moved)}>
          {saving ? "Updating…" : "Update message"}
        </Button>
        <Button type="button" variant="ghost" disabled={saving} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

const messageHint = (own: boolean, moved: boolean) => {
  if (own && moved) return "Your own text is kept, so check that it says the new dates.";
  if (own) return "Your own text is kept.";
  return moved ? "DOIT writes the message again with the new dates." : "Change a date, and DOIT writes the message again.";
};
