"use client";

import { useState } from "react";

import { ExecutionCard } from "@/components/app/execution-card";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { useUser } from "@/hooks/use-user";
import { dueLabel, duration } from "@/lib/format";
import { useDecideTogether } from "@/services/queries";
import type { Execution, Preview } from "@/types/api";

const HEADINGS = { add: "To add", change: "To change", remove: "To remove" } as const;

/** What a message suggests. Several things that can be confirmed together share one card. */
export function Executions({ executions, conversationId }: { executions: Execution[]; conversationId: string }) {
  const [apart, setApart] = useState(false);
  const waiting = executions.filter((e) => e.group && e.status === "proposed");
  const together = !apart && waiting.length > 1 ? waiting : [];
  return (
    <>
      {executions
        .filter((e) => !together.includes(e))
        .map((e) => (
          <ExecutionCard key={e.id} execution={e} conversationId={conversationId} />
        ))}
      {together.length > 0 && <TogetherCard executions={together} conversationId={conversationId} onApart={() => setApart(true)} />}
    </>
  );
}

function TogetherCard({ executions, conversationId, onApart }: { executions: Execution[]; conversationId: string; onApart: () => void }) {
  const { timezone } = useUser().preferences;
  const decide = useDecideTogether(conversationId);
  const [off, setOff] = useState<string[]>([]);
  const chosen = executions.filter((e) => !off.includes(e.id));
  const answer = (approve: Execution[]) =>
    decide.mutate({
      approve: approve.map((e) => e.id),
      reject: executions.filter((e) => !approve.includes(e)).map((e) => e.id),
    });
  return (
    <section className="panel grid gap-4 p-5" aria-label={`${executions.length} suggestions`}>
      {(["add", "change", "remove"] as const).map((group) => {
        const items = executions.filter((e) => e.group === group);
        return (
          items.length > 0 && (
            <div key={group}>
              <h3 className="text-sm font-medium text-muted-foreground">{HEADINGS[group]}</h3>
              <ul className="mt-1 divide-y">
                {items.map((e) => (
                  <li key={e.id}>
                    <label className="flex items-start gap-3 py-2.5">
                      <Checkbox
                        className="mt-0.5 size-5"
                        checked={!off.includes(e.id)}
                        disabled={decide.isPending}
                        onCheckedChange={(on) => setOff((all) => (on ? all.filter((id) => id !== e.id) : [...all, e.id]))}
                      />
                      <span className="min-w-0">
                        <span className="block font-medium">{e.summary}</span>
                        <span className="block text-sm text-muted-foreground">{e.preview && detail(e.preview, timezone)}</span>
                        <Clash preview={e.preview} />
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          )
        );
      })}
      <div className="flex flex-wrap gap-2">
        <Button disabled={decide.isPending || !chosen.length} onClick={() => answer(chosen)}>
          {decide.isPending ? "Working…" : chosen.length === executions.length ? `Confirm all ${chosen.length}` : `Confirm ${chosen.length}`}
        </Button>
        <Button variant="outline" disabled={decide.isPending} onClick={onApart}>
          Show each one
        </Button>
        <Button variant="ghost" disabled={decide.isPending} onClick={() => answer([])}>
          No thanks
        </Button>
      </div>
    </section>
  );
}

function Clash({ preview }: { preview: Preview | null }) {
  const names = preview?.type === "meeting" || preview?.type === "meeting_move" ? preview.conflicts : [];
  return names.length > 0 && <span className="block text-sm text-warning">Overlaps with {names.join(", ")}</span>;
}

/** The one line that tells suggestions apart. "Show each one" has the rest. */
function detail(p: Preview, timezone: string): string {
  const at = (iso: string) => dueLabel(iso, timezone);
  switch (p.type) {
    case "drafts":
      return p.tasks.map((t) => t.title).join(", ");
    case "task":
      return [
        duration(p.task.estimated_minutes), p.task.deadline && `due ${at(p.task.deadline)}`,
        p.task.remind_at && `reminder ${at(p.task.remind_at)}`,
      ].filter(Boolean).join(", ");
    case "meeting":
      return [at(p.starts_at), p.guests?.length && `invites ${p.guests.join(", ")}`].filter(Boolean).join(", ");
    case "meeting_move":
      return `${at(p.before.starts_at)} → ${at(p.starts_at)}`;
    case "meeting_cancel":
      return [p.all_day ? "All day" : at(p.starts_at), p.mine && p.guests > 0 && "guests are told"].filter(Boolean).join(", ");
    case "changes":
      return Object.keys(p.after).map((key) => (key === "remind_at" ? "reminder" : key.replaceAll("_", " "))).join(", ");
    case "days":
    case "plan": {
      const work = (p.type === "plan" ? p.plan.blocks : p.blocks).filter((b) => b.kind === "task");
      return [...new Set(work.map((b) => b.title))].join(", ");
    }
    case "delete":
      return "This can't be undone.";
    default:
      return "";
  }
}
