"use client";

import { AudioLines, Camera, Captions, FileText, ListPlus, type LucideIcon, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { TaskDialog } from "@/components/app/task-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { DOCUMENTS, handOff, type HandOff } from "@/lib/handoff";
import { useSystemStatus } from "@/services/queries";

/** One place to give DOIT anything, from every page. C opens it, and N opens a new task. */
export function Capture() {
  const [open, setOpen] = useState<"capture" | "task" | null>(null);
  const [text, setText] = useState("");
  const router = useRouter();
  const { data: status } = useSystemStatus();
  const photo = useRef<HTMLInputElement>(null);
  const paper = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || e.isComposing) return;
      const at = e.target as HTMLElement;
      if (at.closest?.("input, textarea, select, [contenteditable], [role=menu]") || document.querySelector('[role="dialog"], [role="menu"]')) return;
      const what = { c: "capture", n: "task" }[e.key.toLowerCase()] as "capture" | "task" | undefined;
      if (!what) return;
      e.preventDefault(); // or the letter is typed into the form
      setOpen(what);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const give = (given: HandOff) => {
    setOpen(null);
    setText("");
    handOff(given);
    router.push("/assistant");
  };
  const ai = !!status?.ai_enabled;
  return (
    <>
      <Button size="sm" className="rounded-full" onClick={() => setOpen("capture")} title="Capture (C)">
        <Plus /> <span className="hidden sm:inline">Capture</span>
        <span className="sr-only sm:hidden">Capture</span>
      </Button>
      <Dialog open={open === "capture"} onOpenChange={(next) => !next && setOpen(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>What&apos;s on your mind?</DialogTitle>
            <DialogDescription>Say it in your own words. DOIT turns it into tasks and asks before it saves anything.</DialogDescription>
          </DialogHeader>
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (text.trim()) give({ text });
            }}
          >
            <Textarea
              autoFocus
              rows={3}
              maxLength={4000}
              aria-label="What's on your mind?"
              placeholder="Remind me to call the bank at 3, or paste a link"
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }}
            />
            <Button type="submit" disabled={!text.trim()}>
              Give it to DOIT
            </Button>
          </form>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Way icon={ListPlus} label="New task" onClick={() => setOpen("task")} />
            {ai && <Way icon={AudioLines} label="Talk" onClick={() => give({ talk: true })} />}
            {ai && <Way icon={Camera} label="Photo" onClick={() => photo.current?.click()} />}
            {ai && <Way icon={FileText} label="Document" onClick={() => paper.current?.click()} />}
            {ai && (
              <Way
                icon={Captions}
                label="Record a meeting"
                onClick={() => {
                  setOpen(null);
                  router.push("/meetings");
                }}
              />
            )}
          </div>
          <input
            ref={photo} type="file" accept="image/*" className="hidden" aria-label="Photo of a list"
            onChange={(e) => e.target.files?.[0] && give({ photo: e.target.files[0] })}
          />
          <input
            ref={paper} type="file" accept={DOCUMENTS} className="hidden" aria-label="Document"
            onChange={(e) => e.target.files?.[0] && give({ document: e.target.files[0] })}
          />
        </DialogContent>
      </Dialog>
      <TaskDialog open={open === "task"} onClose={() => setOpen(null)} />
    </>
  );
}

function Way({ icon: Icon, label, onClick }: { icon: LucideIcon; label: string; onClick: () => void }) {
  return (
    <Button variant="outline" className="h-auto flex-col gap-1.5 py-3 whitespace-normal" onClick={onClick}>
      <Icon className="size-5 text-primary" /> {label}
    </Button>
  );
}
