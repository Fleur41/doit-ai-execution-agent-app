"use client";

import { cn } from "cn";
import { useState } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useUser } from "@/hooks/use-user";
import { dueLabel, duration, fromLocalInput, toLocalInput } from "@/lib/format";
import { useDeleteProject, useSaveProject } from "@/services/queries";
import type { Project, ProjectColor } from "@/types/api";

export const COLORS: Record<ProjectColor, string> = {
  violet: "bg-violet-500",
  blue: "bg-sky-500",
  green: "bg-emerald-500",
  orange: "bg-orange-500",
  pink: "bg-pink-500",
  red: "bg-red-500",
};

export function ProjectBar({ project: p, className }: { project: Project; className?: string }) {
  const total = p.tasks_open + p.tasks_done;
  return (
    <span className={cn("block h-2 overflow-hidden rounded-full bg-muted", className)} aria-hidden>
      <span
        className={cn("block h-full rounded-full transition-[width] duration-300", COLORS[p.color])}
        style={{ width: `${total ? (p.tasks_done / total) * 100 : 0}%` }}
      />
    </span>
  );
}

/** Such as "3 of 5 tasks done, 1h 20m left". */
export function progressText(p: Project) {
  const total = p.tasks_open + p.tasks_done;
  if (!total) return "No tasks yet";
  if (!p.tasks_open) return total === 1 ? "Its task is done" : `All ${total} tasks done`;
  return `${p.tasks_done} of ${total} ${total === 1 ? "task" : "tasks"} done, ${duration(p.minutes_left)} left`;
}

export function ProjectDue({ project: p, now }: { project: Project; now: number }) {
  const { timezone } = useUser().preferences;
  if (!p.deadline) return null;
  const late = p.tasks_open > 0 && Date.parse(p.deadline) < now;
  return (
    <span className={cn("text-sm text-muted-foreground", late && "text-destructive")}>
      {late ? "Overdue: " : "Due "}
      {dueLabel(p.deadline, timezone, now)}
    </span>
  );
}

export function ProjectDialog({ project, onClose, onSaved }: { project?: Project; onClose: () => void; onSaved?: (p: Project) => void }) {
  const { timezone } = useUser().preferences;
  const save = useSaveProject();
  const [name, setName] = useState(project?.name ?? "");
  const [color, setColor] = useState(project?.color);
  const [deadline, setDeadline] = useState(project?.deadline ? toLocalInput(project.deadline, timezone) : "");
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{project ? "Edit project" : "New project"}</DialogTitle>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!name.trim()) return;
            save.mutate(
              { id: project?.id, data: { name: name.trim(), color, deadline: deadline ? fromLocalInput(deadline, timezone) : null } },
              {
                onSuccess: (saved) => {
                  onClose();
                  onSaved?.(saved);
                },
              },
            );
          }}
        >
          <Field id="project-name" label="What do you want to achieve?" hint="Such as Bakery launch or Move house.">
            <Input id="project-name" autoFocus maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field id="project-deadline" label="Deadline (optional)">
            <Input id="project-deadline" type="datetime-local" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          </Field>
          <fieldset>
            <legend className="mb-2 text-sm font-medium">Colour</legend>
            <div className="flex gap-3">
              {(Object.keys(COLORS) as ProjectColor[]).map((c) => (
                <label key={c} className="cursor-pointer">
                  <input type="radio" name="color" className="peer sr-only" aria-label={c} checked={c === color} onChange={() => setColor(c)} />
                  <span
                    className={cn(
                      "block size-8 rounded-full ring-offset-2 ring-offset-background peer-checked:ring-2 peer-checked:ring-foreground peer-focus-visible:ring-2 peer-focus-visible:ring-ring",
                      COLORS[c],
                    )}
                  />
                </label>
              ))}
            </div>
          </fieldset>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || save.isPending}>
              {project ? "Save changes" : "Create project"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function DeleteProjectDialog({ project, onClose, onDeleted }: { project: Project; onClose: () => void; onDeleted?: () => void }) {
  const remove = useDeleteProject();
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete this project?</DialogTitle>
          <DialogDescription>“{project.name}” goes away. Its tasks stay in your list.</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Keep it
          </Button>
          <Button
            variant="destructive"
            disabled={remove.isPending}
            onClick={() =>
              remove.mutate(project.id, {
                onSuccess: () => {
                  onClose();
                  onDeleted?.();
                },
              })
            }
          >
            Delete project
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
