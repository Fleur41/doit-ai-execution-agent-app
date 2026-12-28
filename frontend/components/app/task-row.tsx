"use client";

import { cn } from "cn";
import { Bell, ChevronDown, MoreHorizontal, Play, Repeat, Sparkles, Star } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageLink } from "@/components/app/page-link";
import { COLORS } from "@/components/app/project";
import { TaskIcon } from "@/components/app/task-icon";
import { WorkDialog } from "@/components/app/work";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { calendarDay, dayKey, dueLabel, duration, shiftDay } from "@/lib/format";
import { repeatLabel } from "@/lib/repeat";
import { useDeleteTask, useSaveTask, useSkipTask, useStartFocus, useToggleStep } from "@/services/queries";
import type { Project, Task } from "@/types/api";

/** `found` is where the words of a search are, if they are not in the title. */
export function TaskRow({ task, project, found, onEdit, onDelete }: { task: Task; project?: Project; found?: string; onEdit: () => void; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const [working, setWorking] = useState(false);
  const save = useSaveTask();
  const skip = useSkipTask();
  const toggle = useToggleStep();
  const start = useStartFocus();
  const router = useRouter();
  const now = useNow(60_000);
  const { timezone } = useUser().preferences;
  const done = task.status === "completed";
  const overdue = !done && !!task.deadline && Date.parse(task.deadline) < now;
  const stepsDone = task.steps.filter((s) => s.is_done).length;
  return (
    <li className="px-4 py-3">
      <div className="flex items-center gap-3">
        <Checkbox
          className="size-5 rounded-full"
          checked={done}
          disabled={save.isPending}
          onCheckedChange={(checked) => save.mutate({ id: task.id, data: { status: checked ? "completed" : "pending" } })}
          aria-label={done ? `Reopen ${task.title}` : `Complete ${task.title}`}
        />
        <span className="hidden size-9 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground sm:grid" aria-hidden>
          <TaskIcon task={task} />
        </span>
        <div className="min-w-0 flex-1">
          <p className={cn("font-medium", done && "text-muted-foreground line-through")}>
            {task.title}
            {task.starred && <Star className="mb-1 ml-1.5 inline size-4 fill-warning text-warning" aria-label="Starred" />}
          </p>
          <p className="flex flex-wrap gap-x-3 text-sm text-muted-foreground">
            <span>{duration(task.estimated_minutes)}</span>
            {task.repeat && (
              <span className="flex items-center gap-1">
                <Repeat className="size-3.5" aria-hidden /> {repeatLabel(task.repeat)}
              </span>
            )}
            {task.remind_at && !done && Date.parse(task.remind_at) > now && (
              <span className="flex items-center gap-1">
                <Bell className="size-3.5" aria-hidden /> <span className="sr-only">Reminder</span> {dueLabel(task.remind_at, timezone, now)}
              </span>
            )}
            {task.link && <PageLink url={task.link} />}
            {project && (
              <Link href={`/tasks?project=${project.id}`} className="flex items-center gap-1.5 hover:text-foreground">
                <span className={cn("size-2 rounded-full", COLORS[project.color])} /> {project.name}
              </Link>
            )}
            {(task.priority === "high" || task.priority === "urgent") && !done && (
              <span className="text-warning">{task.priority === "urgent" ? "Urgent" : "High priority"}</span>
            )}
            {task.deadline && !done && (
              <span className={cn(overdue && "text-destructive")}>
                {overdue ? "Overdue: " : "Due "}
                {dueLabel(task.deadline, timezone, now)}
              </span>
            )}
          </p>
          {!done && <LastDays task={task} today={dayKey(new Date(now), timezone)} />}
          {found && <p className="mt-1 text-sm break-words text-muted-foreground">{found}</p>}
          {!found && task.link && task.description && !done && <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{task.description}</p>}
          {task.steps.length > 0 && !done && (
            <span className="mt-2 mb-1 block h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
              <span
                className="fill-accent-gradient block h-full rounded-full transition-[width] duration-300"
                style={{ width: `${(stepsDone / task.steps.length) * 100}%` }}
              />
            </span>
          )}
        </div>
        {task.steps.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(!open)} aria-expanded={open}>
            {stepsDone}/{task.steps.length} <span className="hidden sm:inline">steps</span>
            <ChevronDown className={cn("transition-transform", open && "rotate-180")} />
          </Button>
        )}
        {(!done || task.output) && (
          <Button variant="outline" size="sm" aria-label={`${task.output ? "See work for" : "Do"} ${task.title}`} onClick={() => setWorking(true)}>
            <Sparkles /> <span className="hidden sm:inline">{task.output ? "See work" : "Do it for me"}</span>
          </Button>
        )}
        {!done && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={`Focus on ${task.title}`}
            onClick={() => start.mutate({ task_id: task.id }, { onSuccess: () => router.push("/focus") })}
          >
            <Play />
          </Button>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger render={<Button variant="ghost" size="icon" aria-label={`More for ${task.title}`} />}>
            <MoreHorizontal />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={onEdit}>Edit</DropdownMenuItem>
            <DropdownMenuItem onClick={() => save.mutate({ id: task.id, data: { starred: !task.starred } })}>
              {task.starred ? "Remove the star" : "Star"}
            </DropdownMenuItem>
            {task.repeat && !done && <DropdownMenuItem onClick={() => skip.mutate(task.id)}>Skip this time</DropdownMenuItem>}
            <DropdownMenuItem variant="destructive" onClick={onDelete}>
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      {working && <WorkDialog task={task} onClose={() => setWorking(false)} />}
      {open && (
        <ul className="mt-2 grid gap-1 pl-8">
          {task.steps.map((s) => (
            <li key={s.id}>
              <label className="flex items-center gap-3 rounded-md py-1.5">
                <Checkbox
                  checked={s.is_done}
                  onCheckedChange={(checked) => toggle.mutate({ task: task.id, step: s.id, done: checked })}
                />
                <span className={cn("text-sm", s.is_done && "text-muted-foreground line-through")}>{s.title}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

/** A circle for each of the last seven days, filled when the task was done. Only if it comes back at least weekly. */
function LastDays({ task, today }: { task: Task; today: string }) {
  if (!task.repeat || !task.done_days.length || /^(weeks|monthly)/.test(task.repeat)) return null;
  const days = Array.from({ length: 7 }, (_, i) => shiftDay(today, i - 6));
  const count = days.filter((d) => task.done_days.includes(d)).length;
  return (
    <span className="mt-1.5 flex gap-1" role="img" aria-label={`Done on ${count} of the last 7 days`}>
      {days.map((d) => (
        <span
          key={d}
          title={calendarDay(d, { weekday: "long" })}
          className={cn("size-3 rounded-full border border-primary/50", task.done_days.includes(d) && "border-primary bg-primary")}
        />
      ))}
    </span>
  );
}

export function DeleteTaskDialog({ task, onClose }: { task: Task | null; onClose: () => void }) {
  const remove = useDeleteTask();
  return (
    <Dialog open={!!task} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete this task?</DialogTitle>
          <DialogDescription>“{task?.title}” will also disappear from your plan{task?.repeat && " and stop repeating"}. This can&apos;t be undone.</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onClose()}>
            Keep it
          </Button>
          <Button
            variant="destructive"
            disabled={remove.isPending}
            onClick={() => task && remove.mutate(task.id, { onSuccess: () => onClose() })}
          >
            Delete task
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
