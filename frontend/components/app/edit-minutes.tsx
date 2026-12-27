"use client";

import { Loader2 } from "lucide-react";
import { useId, useState } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import { useEditRecording } from "@/services/queries";
import type { Recording } from "@/types/api";

export function EditMinutes({ recording: r, onDone }: { recording: Recording; onDone: () => void }) {
  const id = useId();
  const [title, setTitle] = useState(r.title);
  const [minutes, setMinutes] = useState(r.minutes);
  // What it was when the editing began, so that only what was changed here is sent.
  const [before] = useState(r);
  const save = useEditRecording(r.id);
  const changed = {
    ...(title.trim() !== before.title && { title }),
    ...(minutes.trim() !== before.minutes.trim() && { minutes }),
  };
  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (Object.keys(changed).length) save.mutate(changed, { onSuccess: onDone });
        else onDone();
      }}
    >
      <Field id={`${id}-title`} label="Title">
        <Input id={`${id}-title`} value={title} maxLength={200} autoFocus onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <Field
        id={`${id}-minutes`}
        label="Minutes"
        error={save.error ? errorMessage(save.error) : undefined}
        hint="What was said stays as it is. “Get it done” reads that, not the minutes."
      >
        <Textarea
          id={`${id}-minutes`}
          className="max-h-[60vh] min-h-48"
          value={minutes}
          maxLength={50_000}
          onChange={(e) => setMinutes(e.target.value)}
        />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" disabled={!title.trim() || !minutes.trim() || save.isPending}>
          {save.isPending && <Loader2 className="animate-spin" />} Save
        </Button>
        <Button type="button" variant="ghost" disabled={save.isPending} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
