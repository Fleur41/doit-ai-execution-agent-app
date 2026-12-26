"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Mic, MonitorSpeaker, Square, Trash2, Upload, Zap } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/app/page-header";
import { WorkText } from "@/components/app/work";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { clock, dueLabel, duration } from "@/lib/format";
import { discardMeeting, sendMeeting, startMeeting, stopMeeting, uploadMeeting, useMeetingRecorder } from "@/lib/meeting-recorder";
import { useDeleteRecording, useFollowUp, useRecordings } from "@/services/queries";
import type { Recording } from "@/types/api";

export default function MeetingsPage() {
  const { data: recordings } = useRecordings();
  return (
    <div className="max-w-3xl">
      <PageHeader title="Meeting minutes" />
      <div className="grid gap-6">
        <Suspense>
          <Recorder />
        </Suspense>
        {recordings?.map((r) => <Minutes key={r.id} recording={r} />)}
        {recordings?.length === 0 && <p className="text-muted-foreground">Your minutes appear here after your first recording.</p>}
      </div>
    </div>
  );
}

function Recorder() {
  const recorder = useMeetingRecorder();
  const client = useQueryClient();
  const now = useNow(1000);
  const [title, setTitle] = useState(useSearchParams().get("title") ?? "");
  const picker = useRef<HTMLInputElement>(null);
  const saved = () => {
    setTitle("");
    void client.invalidateQueries({ queryKey: ["recordings"] });
  };
  const failed = (e: unknown) => toast.error(errorMessage(e));
  const start = (online: boolean) => startMeeting(title, online, saved).catch(failed);

  if (recorder.step === "recording") {
    return (
      <section className="panel grid justify-items-center gap-4 p-8 text-center">
        <p className="flex items-center gap-2 font-medium">
          <span className="size-3 animate-pulse rounded-full bg-destructive" /> Recording{recorder.title && `: ${recorder.title}`}
        </p>
        <p className="font-mono text-4xl tabular-nums">{clock(Math.max(0, (now - recorder.startedAt) / 1000))}</p>
        <p className="text-sm text-muted-foreground">
          {recorder.online ? "Keep the meeting's tab and this one open." : "Keep this tab open."} You can use the rest of DOIT.
        </p>
        {recorder.silent && (
          <p role="alert" className="max-w-md text-sm text-warning">
            No sound has come from the meeting yet. If people are talking, stop, start again, and choose the meeting&apos;s own tab with its
            audio turned on.
          </p>
        )}
        <Button onClick={stopMeeting}>
          <Square /> Stop and write the minutes
        </Button>
      </section>
    );
  }
  if (recorder.step === "uploading") {
    return (
      <section className="panel flex items-center gap-3 p-6" role="status">
        <Loader2 className="animate-spin" /> Sending the recording. Keep this tab open.
      </section>
    );
  }
  if (recorder.step === "unsent") {
    return (
      <section className="panel grid gap-3 p-6">
        <p role="alert">The recording was not sent: {recorder.error}</p>
        <div className="flex gap-2">
          <Button onClick={sendMeeting}>Try again</Button>
          <Button variant="ghost" onClick={discardMeeting}>
            Delete it
          </Button>
        </div>
      </section>
    );
  }
  return (
    <section className="panel grid gap-4 p-6">
      <Field id="meeting" label="What is the meeting about? (optional)">
        <Input id="meeting" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => start(true)}>
          <MonitorSpeaker /> Record an online meeting
        </Button>
        <Button variant="outline" onClick={() => start(false)}>
          <Mic /> Record this room
        </Button>
        <Button variant="outline" onClick={() => picker.current?.click()}>
          <Upload /> Upload a recording
        </Button>
        <input
          ref={picker}
          type="file"
          accept="audio/*,.opus,.m4a"
          aria-label="Recording to upload"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = ""; // so that the same file can be chosen again
            if (file) uploadMeeting(file, title, saved).catch(failed);
          }}
        />
      </div>
      <p className="text-sm text-muted-foreground">
        For an online meeting, join it in a browser tab first, then choose that tab and turn on its audio. Tell everyone that you are
        recording. Sarvam AI writes down what is said, and DOIT keeps the text, not the audio. Up to two hours.
      </p>
    </section>
  );
}

function Minutes({ recording: r }: { recording: Recording }) {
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
