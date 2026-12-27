"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Mic, MonitorSpeaker, Square, Upload } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { toast } from "sonner";

import { Minutes } from "@/components/app/minutes";
import { PageHeader } from "@/components/app/page-header";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useNow } from "@/hooks/use-now";
import { errorMessage } from "@/lib/api";
import { clock } from "@/lib/format";
import { discardMeeting, sendMeeting, startMeeting, stopMeeting, uploadMeeting, useMeetingRecorder } from "@/lib/meeting-recorder";
import { useRecordings } from "@/services/queries";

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
