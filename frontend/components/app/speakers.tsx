"use client";

import { Pencil } from "lucide-react";
import { useId, useState } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { useNameSpeaker } from "@/services/queries";
import type { RecordingDetail, Speaker } from "@/types/api";

/** Everyone who speaks in a meeting. Choose one to say who it is. */
export function Speakers({ recording: r }: { recording: RecordingDetail }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const speaker = r.speakers.find((s) => s.name === chosen);
  if (!r.speakers.length) return null;
  return (
    <div className="grid gap-3">
      <p className="text-sm text-muted-foreground">Choose a speaker to give them a name.</p>
      <div className="flex flex-wrap gap-2">
        {r.speakers.map((s) => (
          <Button
            key={s.name}
            variant={s === speaker ? "secondary" : "outline"}
            size="sm"
            className="max-w-full"
            aria-expanded={s === speaker}
            aria-label={`Name ${s.name}`}
            onClick={() => setChosen(s === speaker ? null : s.name)}
          >
            <Pencil /> <span className="truncate">{s.name}</span>
          </Button>
        ))}
      </div>
      {speaker && <NameForm key={speaker.name} recording={r} speaker={speaker} onDone={() => setChosen(null)} />}
    </div>
  );
}

function NameForm({ recording: r, speaker, onDone }: { recording: RecordingDetail; speaker: Speaker; onDone: () => void }) {
  const me = useUser().full_name;
  const id = useId();
  const [name, setName] = useState(/^Speaker \d+$/.test(speaker.name) ? "" : speaker.name);
  const save = useNameSpeaker(r.id);
  const typed = name.trim().replace(/\s+/g, " ").toLowerCase();
  const twin = r.speakers.find((s) => s !== speaker && s.name.toLowerCase() === typed);
  return (
    <form
      className="grid gap-3 rounded-2xl border p-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate({ speaker: speaker.name, name }, { onSuccess: onDone });
      }}
    >
      {speaker.said && <p className="text-sm text-muted-foreground">They said: “{speaker.said}”</p>}
      <Field
        id={id}
        label={`Who is ${speaker.name}?`}
        error={save.error ? errorMessage(save.error) : undefined}
        hint={twin && `${twin.name} is already in this meeting. Both become one person, and you can't undo that.`}
      >
        <Input
          id={id}
          value={name}
          maxLength={60}
          autoFocus
          autoComplete="off"
          onChange={(e) => {
            setName(e.target.value);
            save.reset(); // an old error would hide the hint
          }}
        />
      </Field>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={!typed || save.isPending}>
          Save name
        </Button>
        <Button type="button" variant="outline" size="sm" disabled={save.isPending} onClick={() => setName(me.slice(0, 60))}>
          It&apos;s me
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
