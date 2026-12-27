"use client";

import { cn } from "cn";
import { ArrowLeft, ChevronDown, Folder, MoreHorizontal, Play, Plus, Repeat, Search, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useDeferredValue, useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { PageLink } from "@/components/app/page-link";
import { COLORS, DeleteProjectDialog, progressText, ProjectBar, ProjectDialog, ProjectDue } from "@/components/app/project";
import { TaskDialog } from "@/components/app/task-dialog";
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
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { dueGroup, dueLabel, duration } from "@/lib/format";
import { repeatLabel } from "@/lib/repeat";
import { type TaskList, useCategories, useDeleteTask, useProjects, useSaveTask, useSkipTask, useStartFocus, useTasks, useToggleStep } from "@/services/queries";
import type { Priority, Project, Task } from "@/types/api";

const PRIORITIES: [Priority, string][] = [
  ["urgent", "bg-destructive"],
  ["high", "bg-destructive"],
  ["medium", "bg-warning"],
  ["low", "bg-success"],
];

/** Neighbours with the same heading, as one list. Finished tasks have no headings. */
function grouped(tasks: Task[], heading: (task: Task) => string) {
  const groups: { heading: string; tasks: Task[] }[] = [];
  for (const task of tasks) {
    const name = heading(task);
    if (groups.at(-1)?.heading === name) groups.at(-1)!.tasks.push(task);
    else groups.push({ heading: name, tasks: [task] });
  }
  return groups;
}

export default function TasksPage() {
  return (
    <Suspense>
      <Chosen />
    </Suspense>
  );
}

function Chosen() {
  const project = useSearchParams().get("project") ?? undefined;
  return <TasksOf key={project} project={project} />;
}

/** All tasks, or those of one project. */
function TasksOf({ project: projectId }: { project?: string }) {
  const [status, setStatus] = useState<TaskList>("open");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<Task | "new" | null>(null);
  const [deleting, setDeleting] = useState<Task | null>(null);
  const [priority, setPriority] = useState<Priority>();
  const [category, setCategory] = useState<string>();
  const { data, isPending, isError, refetch } = useTasks(status, { q: useDeferredValue(search.trim()), priority, category, project: projectId });
  const { data: projects = [], isSuccess: projectsKnown } = useProjects();
  const project = projects.find((p) => p.id === projectId);
  const { data: used = [] } = useCategories(status);
  const categories = category && !used.includes(category) ? [...used, category] : used; // the chosen one stays, so it can be switched off
  const now = useNow(60_000);
  const { timezone } = useUser().preferences;
  const remove = useDeleteTask();

  return (
    <>
      {projectId && (
        <Link href="/projects" className="mt-4 -mb-2 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" /> Projects
        </Link>
      )}
      <PageHeader title={projectId ? (project?.name ?? (projectsKnown ? "This project no longer exists" : "Project")) : "Tasks"}>
        {project && <ProjectMenu project={project} />}
        {!projectId && (
          <Button variant="outline" nativeButton={false} render={<Link href="/projects" />}>
            <Folder /> Projects
          </Button>
        )}
        <Button onClick={() => setEditing("new")}>
          <Plus /> New task
        </Button>
      </PageHeader>
      {project && (
        <div className="panel mb-6 grid gap-3 p-5">
          <p className="flex flex-wrap justify-between gap-x-4 text-sm text-muted-foreground">
            {progressText(project)} <ProjectDue project={project} now={now} />
          </p>
          <ProjectBar project={project} />
        </div>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs value={status} onValueChange={(v) => setStatus(v as typeof status)}>
          <TabsList>
            <TabsTrigger value="open">To do</TabsTrigger>
            <TabsTrigger value="in_progress">In progress</TabsTrigger>
            <TabsTrigger value="completed">Done</TabsTrigger>
          </TabsList>
        </Tabs>
        <div className="relative ml-auto w-full sm:w-64">
          <Search className="absolute top-3 left-3 size-4 text-muted-foreground" />
          <Input
            aria-label="Search tasks"
            placeholder="Search tasks"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>
      <div className="mb-6 flex flex-wrap items-center gap-2">
        <div role="group" aria-label="Priority" className="flex flex-wrap gap-2">
          {PRIORITIES.map(([p, color]) => (
            <FilterChip key={p} on={p === priority} onClick={() => setPriority(p === priority ? undefined : p)}>
              <span className={cn("size-1.5 rounded-full", color)} />
              <span className="inline-block first-letter:uppercase">{p}</span>
            </FilterChip>
          ))}
        </div>
        {(categories.length > 1 || category) && (
          <div role="group" aria-label="Category" className="flex flex-wrap gap-2 sm:border-l sm:pl-2">
            {categories.map((c) => (
              <FilterChip key={c} on={c === category} onClick={() => setCategory(c === category ? undefined : c)}>
                <span className="inline-block first-letter:uppercase">{c}</span>
              </FilterChip>
            ))}
          </div>
        )}
      </div>

      {isPending && <Skeleton className="h-64 rounded-2xl" />}
      {isError && (
        <div className="panel p-8 text-center">
          <p>Your tasks could not be loaded.</p>
          <Button variant="outline" className="mt-3" onClick={() => refetch()}>
            Try again
          </Button>
        </div>
      )}
      {data && !data.items.length && (
        <p className="panel p-10 text-center text-muted-foreground">
          {search.trim() || priority || category
            ? "No tasks match."
            : projectId && status === "open"
              ? "No open tasks in this project."
              : status === "open"
              ? "Nothing to do. Add a task, or tell the assistant what's on your mind."
              : status === "in_progress"
                ? "Nothing in progress. Start a focus session on a task and it appears here."
                : "Finished tasks will show up here."}
        </p>
      )}
      {!!data?.items.length && (
        <div className="grid gap-6">
          {grouped(data.items, (t) => (status === "completed" ? "" : dueGroup(t.deadline, timezone, now))).map(({ heading, tasks }) => (
            <section key={heading} aria-label={heading || undefined}>
              {heading && <h2 className={cn("mb-2 px-1 font-semibold", heading === "Overdue" ? "text-destructive" : "text-primary")}>{heading}</h2>}
              <ul className="panel divide-y">
                {tasks.map((t) => (
                  <TaskRow key={t.id} task={t} project={projectId ? undefined : projects.find((p) => p.id === t.project_id)} onEdit={() => setEditing(t)} onDelete={() => setDeleting(t)} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      {data && data.total > data.items.length && (
        <p className="mt-3 text-sm text-muted-foreground">
          Showing the first {data.items.length} of {data.total}. Search or filter to find the rest.
        </p>
      )}

      <TaskDialog project={projectId} task={editing === "new" ? undefined : (editing ?? undefined)} open={!!editing} onClose={() => setEditing(null)} />
      <Dialog open={!!deleting} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this task?</DialogTitle>
            <DialogDescription>“{deleting?.title}” will also disappear from your plan{deleting?.repeat && " and stop repeating"}. This can&apos;t be undone.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              Keep it
            </Button>
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
            >
              Delete task
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ProjectMenu({ project }: { project: Project }) {
  const [open, setOpen] = useState<"edit" | "delete">();
  const router = useRouter();
  return (
    <>
      <Button variant="ghost" onClick={() => setOpen("delete")}>
        Delete
      </Button>
      <Button variant="outline" onClick={() => setOpen("edit")}>
        Edit project
      </Button>
      {open === "edit" && <ProjectDialog project={project} onClose={() => setOpen(undefined)} />}
      {open === "delete" && <DeleteProjectDialog project={project} onClose={() => setOpen(undefined)} onDeleted={() => router.push("/projects")} />}
    </>
  );
}

/** Pressing the chosen one again shows everything. */
function FilterChip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={on}
      className={cn(
        "flex h-9 items-center gap-2 rounded-full border px-3.5 text-sm font-medium text-muted-foreground hover:bg-muted",
        on && "border-primary bg-accent text-accent-foreground hover:bg-accent",
      )}
    >
      {children}
    </button>
  );
}

function TaskRow({ task, project, onEdit, onDelete }: { task: Task; project?: Project; onEdit: () => void; onDelete: () => void }) {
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
        <div className="min-w-0 flex-1">
          <p className={cn("font-medium", done && "text-muted-foreground line-through")}>{task.title}</p>
          <p className="flex flex-wrap gap-x-3 text-sm text-muted-foreground">
            <span>{duration(task.estimated_minutes)}</span>
            {task.repeat && (
              <span className="flex items-center gap-1">
                <Repeat className="size-3.5" aria-hidden /> {repeatLabel(task.repeat)}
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
          {task.link && task.description && !done && <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{task.description}</p>}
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
