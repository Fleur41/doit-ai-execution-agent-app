"use client";

import { Play, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { duration } from "@/lib/format";
import type { Suggestion } from "@/lib/suggestion";
import { useStartFocus } from "@/services/queries";

export function SuggestionCard({ suggestion }: { suggestion: Suggestion }) {
  const start = useStartFocus();
  const router = useRouter();
  const { taskId, title, minutes, why } = suggestion;
  return (
    <section aria-label="Suggestion" className="panel flex flex-wrap items-center gap-4 border-primary/50 p-5">
      <div className="min-w-0 flex-1 basis-64">
        <p className="flex items-center gap-2 text-sm font-medium text-primary">
          <Sparkles className="size-4" aria-hidden /> DOIT suggests
        </p>
        <h2 className="mt-1 text-lg font-semibold">{title}</h2>
        <p className="text-sm text-muted-foreground">{why}</p>
      </div>
      <Button
        size="lg"
        className="w-full sm:w-auto"
        disabled={start.isPending}
        onClick={() => start.mutate({ task_id: taskId, minutes }, { onSuccess: () => router.push("/focus") })}
      >
        <Play /> Focus for {duration(minutes)}
      </Button>
    </section>
  );
}
