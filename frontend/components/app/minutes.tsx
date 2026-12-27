"use client";

import { Captions, Loader2, Pencil, Trash2, Zap } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { EditMinutes } from "@/components/app/edit-minutes";
import { Marked } from "@/components/app/marked";
import { Speakers } from "@/components/app/speakers";
import { WorkText } from "@/components/app/work";
import { Button } from "@/components/ui/button";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { dueLabel, duration } from "@/lib/format";
import { useDeleteRecording, useFollowUp, useTranscript } from "@/services/queries";
import type { Recording } from "@/types/api";

/** With the `words` of a search, it opens at the place where they are: in the minutes, or else in what was said. */
export function Minutes({ recording: r, words = [] }: { recording: Recording; words?: string[] }) {
  const { timezone } = useUser().preferences;
  const remove = useDeleteRecording();
  const [sure, setSure] = useState(false);
  const [editing, setEditing] = useState(false);
  const has = (text: string) => (w: string) => text.toLowerCase().includes(w.toLowerCase());
  const missing = words.filter((w) => !has(r.title)(w));
  const inMinutes = missing.length > 0 && missing.every(has(r.minutes));
  const [showSaid, setShowSaid] = useState(missing.length > 0 && !inMinutes);
  const said = useTranscript(r.id, showSaid);
  const followUp = useFollowUp();
  const router = useRouter();
  return (
    <section className="panel grid gap-3 p-6" aria-label={r.title}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold">{r.title}</h2>
          <p className="text-sm text-muted-foreground">
            {dueLabel(r.started_at, timezone)}, {duration(Math.max(1, Math.round(r.seconds / 60)))}
          </p>
        </div>
        {r.status === "ready" && !editing && (
          <Button variant="ghost" size="icon" aria-label={`Edit ${r.title}`} onClick={() => setEditing(true)}>
            <Pencil />
          </Button>
        )}
        {sure ? (
          <Button variant="destructive" size="sm" disabled={remove.isPending} onClick={() => remove.mutate(r.id)}>
            Delete for good
          </Button>
        ) : (
          <Button variant="ghost" size="icon" aria-label={`Delete ${r.title}`} onClick={() => setSure(true)}>
            <Trash2 />
          </Button>
        )}
      </div>
      {r.status === "processing" && (
        <p role="status" className="flex items-center gap-2 text-muted-foreground">
          <Loader2 className="size-4 animate-spin" /> Writing the minutes. You can leave this page.
        </p>
      )}
      {r.status === "failed" && <p className="text-destructive">{r.error}</p>}
      {r.status === "ready" && (
        <>
          {editing ? (
            <EditMinutes recording={r} onDone={() => setEditing(false)} />
          ) : (
            <WorkText text={r.minutes} words={inMinutes ? missing : undefined} />
          )}
          <Button variant="ghost" className="justify-self-start" aria-expanded={showSaid} onClick={() => setShowSaid(!showSaid)}>
            <Captions /> {showSaid ? "Hide what was said" : "Show what was said"}
          </Button>
          {showSaid &&
            (said.data ? (
              <>
                <Speakers recording={said.data} />
                <p className="max-h-96 overflow-y-auto rounded-2xl bg-secondary p-4 text-sm whitespace-pre-wrap" tabIndex={0}>
                  {missing.length && !inMinutes ? <Marked text={said.data.transcript} words={missing} jump /> : said.data.transcript}
                </p>
              </>
            ) : said.error ? (
              <p role="alert" className="flex items-center gap-3 text-destructive">
                {errorMessage(said.error)}
                <Button variant="outline" size="sm" onClick={() => said.refetch()}>
                  Try again
                </Button>
              </p>
            ) : (
              <Loader2 className="size-4 animate-spin" aria-label="Loading" />
            ))}
          <div className="grid gap-2 border-t pt-4">
            <Button
              size="lg"
              disabled={followUp.isPending}
              onClick={() => followUp.mutate(r.id, { onSuccess: (m) => router.push(`/assistant?conversation=${m.conversation_id}`) })}
            >
              {followUp.isPending ? <Loader2 className="animate-spin" /> : <Zap />}
              {followUp.isPending ? "Finding every promise…" : "Get it done"}
            </Button>
            <p className="text-center text-sm text-muted-foreground">
              Your promises become a plan. Everyone else&apos;s become a WhatsApp reminder. You approve each one.
            </p>
          </div>
        </>
      )}
    </section>
  );
}
