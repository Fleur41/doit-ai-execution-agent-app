"use client";

import { cn } from "cn";
import { ArrowLeft, Folder, Plus, Search, Star } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useDeferredValue, useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { DeleteProjectDialog, progressText, ProjectBar, ProjectDialog, ProjectDue } from "@/components/app/project";
import { TaskDialog } from "@/components/app/task-dialog";
import { DeleteTaskDialog, TaskRow } from "@/components/app/task-row";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { dueGroup } from "@/lib/format";
import { type TaskList, useCategories, useProjects, useTaskCounts, useTasks } from "@/services/queries";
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
  const [starred, setStarred] = useState(false);
  const { data: counts } = useTaskCounts(projectId);
  const { data, isPending, isError, refetch } = useTasks(status, { q: useDeferredValue(search.trim()), priority, category, starred, project: projectId });
  const { data: projects = [], isSuccess: projectsKnown } = useProjects();
  const project = projects.find((p) => p.id === projectId);
  const { data: used = [] } = useCategories(status);
  const categories = category && !used.includes(category) ? [...used, category] : used; // the chosen one stays, so it can be switched off
  const now = useNow(60_000);
  const { timezone } = useUser().preferences;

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
            {([["open", "To do"], ["in_progress", "In progress"], ["completed", "Done"]] as const).map(([value, label]) => (
              <TabsTrigger key={value} value={value}>
                {label}
                {!!counts?.[value] && <span className="ml-1 text-xs text-muted-foreground tabular-nums">{counts[value]}</span>}
              </TabsTrigger>
            ))}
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
        <FilterChip on={starred} onClick={() => setStarred(!starred)}>
          <Star className={cn("size-3.5", starred && "fill-warning text-warning")} aria-hidden /> Starred
        </FilterChip>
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
          {search.trim() || priority || category || starred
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
      <DeleteTaskDialog task={deleting} onClose={() => setDeleting(null)} />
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
