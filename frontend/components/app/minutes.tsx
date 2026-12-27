"use client";

import { Loader2, Trash2, Zap } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { WorkText } from "@/components/app/work";
import { Button } from "@/components/ui/button";
import { useUser } from "@/hooks/use-user";
import { dueLabel, duration } from "@/lib/format";
import { useDeleteRecording, useFollowUp } from "@/services/queries";
import type { Recording } from "@/types/api";

export function Minutes({ recording: r }: { recording: Recording }) {
  const { timezone } = useUser().preferences;
  const remove = useDeleteRecording();
  const [sure, setSure] = useState(false);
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
          <WorkText text={r.minutes} />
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
