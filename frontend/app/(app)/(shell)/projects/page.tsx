"use client";

import { cn } from "cn";
import { Folder, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/app/page-header";
import { COLORS, progressText, ProjectBar, ProjectDialog, ProjectDue } from "@/components/app/project";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/use-now";
import { useProjects } from "@/services/queries";

export default function ProjectsPage() {
  const { data: projects, isPending, isError, refetch } = useProjects();
  const [creating, setCreating] = useState(false);
  const router = useRouter();
  const now = useNow(60_000);
  return (
    <>
      <PageHeader title="Projects">
        <Button onClick={() => setCreating(true)}>
          <Plus /> New project
        </Button>
      </PageHeader>
      {isPending && <Skeleton className="h-48 rounded-2xl" />}
      {isError && (
        <div className="panel p-8 text-center">
          <p>Your projects could not be loaded.</p>
          <Button variant="outline" className="mt-3" onClick={() => refetch()}>
            Try again
          </Button>
        </div>
      )}
      {projects?.length === 0 && (
        <p className="panel p-10 text-center text-muted-foreground">
          A project keeps the tasks for one goal together and shows how far along you are. Create one, or let a meeting start it.
        </p>
      )}
      {!!projects?.length && (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {projects.map((p) => (
            <li key={p.id}>
              <Link href={`/tasks?project=${p.id}`} className="panel grid h-full content-start gap-3 p-5 hover:border-primary/50">
                <span className="flex items-center gap-3">
                  <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl text-white", COLORS[p.color])}>
                    <Folder className="size-5" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{p.name}</span>
                    <ProjectDue project={p} now={now} />
                  </span>
                </span>
                <ProjectBar project={p} />
                <span className="text-sm text-muted-foreground">{progressText(p)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {creating && <ProjectDialog onClose={() => setCreating(false)} onSaved={(p) => router.push(`/tasks?project=${p.id}`)} />}
    </>
  );
}
