"use client";

import { cn } from "cn";
import { Captions, ChevronDown, Folder, MessageCircle, Search } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Minutes } from "@/components/app/minutes";
import { PageHeader } from "@/components/app/page-header";
import { COLORS, progressText } from "@/components/app/project";
import { TaskDialog } from "@/components/app/task-dialog";
import { DeleteTaskDialog, TaskRow } from "@/components/app/task-row";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { dueLabel } from "@/lib/format";
import { useProjects, useSearch } from "@/services/queries";
import type { Found, Recording, Task } from "@/types/api";

export default function SearchPage() {
  return (
    <Suspense>
      <Finder />
    </Suspense>
  );
}

function Finder() {
  const q = useSearchParams().get("q") ?? "";
  const [typed, setTyped] = useState(q);
  useEffect(() => {
    // Asks once someone stops typing. The address keeps the words, so that going back shows the same results.
    const words = typed.trim();
    const timer = setTimeout(() => window.history.replaceState(null, "", words ? `/search?${new URLSearchParams({ q: words })}` : "/search"), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const { data, error, refetch } = useSearch(q);
  return (
    <div className="max-w-3xl">
      <PageHeader title="Search" />
      <div className="relative mb-6">
        <Search className="absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input
          type="search"
          autoFocus
          aria-label="Search everything"
          placeholder="A word you remember"
          maxLength={100}
          className="h-13 pl-12 text-base"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
      </div>
      {!q ? (
        <p className="text-muted-foreground">Finds tasks, projects, saved links, meetings and conversations, also by your notes, your steps and what was said.</p>
      ) : error ? (
        <div className="panel grid justify-items-start gap-3 p-6">
          <p>{errorMessage(error)}</p>
          <Button onClick={() => refetch()}>Try again</Button>
        </div>
      ) : data ? (
        <Results found={data} words={q} />
      ) : (
        <Skeleton className="h-64 rounded-2xl" />
      )}
    </div>
  );
}

function Results({ found, words }: { found: Found; words: string }) {
  const { data: projects = [] } = useProjects();
  const { timezone } = useUser().preferences;
  const [editing, setEditing] = useState<Task | null>(null);
  const [deleting, setDeleting] = useState<Task | null>(null);
  const count = found.tasks.length + found.projects.length + found.meetings.length + found.conversations.length;
  return (
    <div className="grid gap-6">
      <p role="status" className={cn(count ? "sr-only" : "panel p-10 text-center text-muted-foreground")}>
        {count ? `${count} found` : "Nothing found. Try fewer words, or another one."}
      </p>
      {found.projects.length > 0 && (
        <Group title="Projects">
          {found.projects.map((p) => (
            <li key={p.id}>
              <Link href={`/tasks?project=${p.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-muted">
                <span className={cn("grid size-9 shrink-0 place-items-center rounded-xl text-white", COLORS[p.color])}>
                  <Folder className="size-4.5" />
                </span>
                <span className="min-w-0">
                  <span className="block truncate font-medium">{p.name}</span>
                  <span className="block text-sm text-muted-foreground">{progressText(p)}</span>
                </span>
              </Link>
            </li>
          ))}
        </Group>
      )}
      {found.tasks.length > 0 && (
        <Group title="Tasks">
          {found.tasks.map((t) => (
            <TaskRow
              key={t.id}
              task={t}
              found={found.excerpts[t.id]}
              project={projects.find((p) => p.id === t.project_id)}
              onEdit={() => setEditing(t)}
              onDelete={() => setDeleting(t)}
            />
          ))}
        </Group>
      )}
      {found.meetings.length > 0 && (
        <section className="grid gap-2">
          <h2 className="px-1 font-semibold text-primary">Meetings</h2>
          {found.meetings.map((m) => (
            <Meeting key={m.id} recording={m} excerpt={found.excerpts[m.id]} words={words} />
          ))}
        </section>
      )}
      {found.conversations.length > 0 && (
        <Group title="Conversations">
          {found.conversations.map((c) => (
            <li key={c.id}>
              <Link href={`/assistant?${new URLSearchParams({ conversation: c.id, ...(found.places[c.id] && { message: found.places[c.id], q: words }) })}`} className="flex items-center gap-3 px-4 py-3 hover:bg-muted">
                <MessageCircle className="size-5 shrink-0 text-primary" aria-hidden />
                <span className="min-w-0">
                  <span className="block font-medium break-words">{c.title}</span>
                  <span className="block text-sm break-words text-muted-foreground">
                    {dueLabel(c.updated_at, timezone)}
                    {found.excerpts[c.id] && <span className="mt-1 block">{found.excerpts[c.id]}</span>}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </Group>
      )}
      {found.more && <p className="text-sm text-muted-foreground">There is more. Add a word to narrow it down.</p>}
      <TaskDialog task={editing ?? undefined} open={!!editing} onClose={() => setEditing(null)} />
      <DeleteTaskDialog task={deleting} onClose={() => setDeleting(null)} />
    </div>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-2 px-1 font-semibold text-primary">{title}</h2>
      <ul className="panel divide-y overflow-hidden">{children}</ul>
    </section>
  );
}

function Meeting({ recording: r, excerpt, words }: { recording: Recording; excerpt?: string; words: string }) {
  const { timezone } = useUser().preferences;
  const [open, setOpen] = useState(false);
  return (
    <div className="grid gap-2">
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="panel flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-muted">
        <Captions className="size-5 shrink-0 text-primary" aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="block font-medium break-words">{r.title}</span>
          <span className="block text-sm break-words text-muted-foreground">
            {dueLabel(r.started_at, timezone)}
            {excerpt && <span className="mt-1 block">{excerpt}</span>}
          </span>
        </span>
        <ChevronDown className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open && <Minutes recording={r} words={words.split(/\s+/).filter(Boolean)} />}
    </div>
  );
}
