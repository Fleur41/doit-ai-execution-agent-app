"use client";

import { Copy, Loader2, Mail, MessageCircle, Sparkles } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Marked } from "@/components/app/marked";
import { Field } from "@/components/field";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useDoTask } from "@/services/queries";
import type { Source, Task } from "@/types/api";

/** Text that DOIT wrote, ready to copy or to open in the user's own email app. `words` are what a search found in it. */
export function WorkText({ text, words, sources = [] }: { text: string; words?: string[]; sources?: Source[] }) {
  const email = /^Subject: *(.+)\n+([\s\S]+)$/.exec(text);
  return (
    <div className="grid gap-3">
      <p className="max-h-96 overflow-y-auto rounded-2xl bg-secondary p-4 text-sm whitespace-pre-wrap" tabIndex={0}>
        {words ? <Marked text={text} words={words} jump /> : text}
      </p>
      {sources.length > 0 && (
        <ol className="grid gap-1 text-sm" aria-label="Sources">
          {sources.map((s) => (
            <li key={s.number} className="flex gap-2">
              <span className="text-muted-foreground">[{s.number}]</span>
              <a href={s.url} target="_blank" rel="noreferrer" className="min-w-0 truncate text-primary hover:underline">
                {s.title}
              </a>
            </li>
          ))}
        </ol>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={() =>
            navigator.clipboard.writeText(text).then(
              () => toast.success("Copied"),
              () => toast.error("Your browser blocked copying. Select the text instead."),
            )
          }
        >
          <Copy /> Copy
        </Button>
        <a
          className={buttonVariants({ variant: "outline" })}
          href={`https://wa.me/?text=${encodeURIComponent(email ? email[2] : text)}`}
          target="_blank"
          rel="noreferrer"
        >
          <MessageCircle /> WhatsApp
        </a>
        {email && (
          <a
            className={buttonVariants({ variant: "outline" })}
            href={`mailto:?subject=${encodeURIComponent(email[1])}&body=${encodeURIComponent(email[2])}`}
          >
            <Mail /> Open in email
          </a>
        )}
      </div>
    </div>
  );
}

export function WorkDialog({ task, onClose }: { task: Task; onClose: () => void }) {
  const work = useDoTask();
  const [instructions, setInstructions] = useState("");
  const text = work.data?.output ?? task.output;
  const questions = work.data?.questions ?? [];
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const answered = questions.filter((q) => answers[q]?.trim());
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{task.title}</DialogTitle>
          <DialogDescription>
            {questions.length
              ? "DOIT needs to know this first, so that it can write the real thing."
              : "DOIT writes what this task needs, such as an email, notes or a checklist. Nothing is sent to anyone."}
          </DialogDescription>
        </DialogHeader>
        {questions.length > 0 && (
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              const details = answered.map((q) => `${q}\n${answers[q].trim()}`).join("\n\n");
              work.mutate({ id: task.id, instructions: `Do this task for me.\n\n${details}`, may_ask: false });
            }}
          >
            {questions.map((q, i) => (
              <Field key={q} id={`answer-${i}`} label={q}>
                <Input id={`answer-${i}`} maxLength={1000} value={answers[q] ?? ""} onChange={(e) => setAnswers({ ...answers, [q]: e.target.value })} />
              </Field>
            ))}
            <Button type="submit" disabled={work.isPending}>
              {work.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
              {work.isPending ? "Working on it…" : answered.length ? "Do it for me" : "Skip and write it anyway"}
            </Button>
          </form>
        )}
        {!questions.length && text && <WorkText text={text} />}
        {!questions.length && <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            work.mutate({ id: task.id, instructions: instructions.trim() }, { onSuccess: () => setInstructions("") });
          }}
        >
          <Field id="instructions" label={text ? "What should change?" : "Anything DOIT should know? (optional)"}>
            <Input id="instructions" maxLength={2000} value={instructions} onChange={(e) => setInstructions(e.target.value)} />
          </Field>
          <Button type="submit" disabled={work.isPending}>
            {work.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
            {work.isPending ? "Working on it…" : text ? "Do it again" : "Do it for me"}
          </Button>
        </form>}
      </DialogContent>
    </Dialog>
  );
}
