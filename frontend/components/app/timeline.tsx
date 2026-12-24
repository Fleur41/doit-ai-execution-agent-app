"use client";

import { cn } from "cn";
import { Check, CircleAlert, Coffee, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { duration, minutesBetween, time } from "@/lib/format";
import type { Block } from "@/types/api";

interface TimelineProps {
  blocks: Block[];
  onFocus?: (block: Block) => void;
  onSkip?: (block: Block) => void;
}

/** A day as a list whose row heights follow duration, with the current block highlighted. */
export function Timeline({ blocks, onFocus, onSkip }: TimelineProps) {
  const now = useNow(30_000);
  const { timezone } = useUser().preferences;
  return (
    <ol className="grid gap-1.5">
      {blocks.map((b) => {
        const minutes = minutesBetween(b.starts_at, b.ends_at);
        const current = b.status === "scheduled" && Date.parse(b.starts_at) <= now && now < Date.parse(b.ends_at);
        const key = `${b.kind}-${b.starts_at}-${b.title}`;
        if (b.kind === "break") {
          return (
            <li key={key} className="flex items-center gap-4 py-0.5 text-sm text-muted-foreground">
              <Time iso={b.starts_at} timezone={timezone} />
              <span className="flex items-center gap-2 pl-4">
                <Coffee className="size-4" /> {duration(minutes)} break
              </span>
            </li>
          );
        }
        return (
          <li key={key} className="flex gap-4" aria-current={current ? "step" : undefined}>
            <Time iso={b.starts_at} timezone={timezone} className="pt-3.5" />
            <div
              style={{ minHeight: Math.min(120, 36 + minutes * 0.8) }}
              className={cn(
                "flex min-w-0 flex-1 items-center gap-3 rounded-xl bg-secondary px-4 py-2.5",
                current && "bg-accent ring-2 ring-primary",
                b.status === "missed" && "border border-dashed border-warning/60 bg-transparent",
              )}
            >
              <span className="min-w-0 flex-1">
                <span className={cn("block font-medium", b.status === "completed" && "text-muted-foreground line-through")}>
                  {b.title}
                </span>
                <span className="flex items-center gap-1.5 text-sm text-muted-foreground">
                  {duration(minutes)}
                  {current && " · now"}
                  {b.status === "missed" && (
                    <span className="inline-flex items-center gap-1 text-warning">
                      <CircleAlert className="size-3.5" /> Missed
                    </span>
                  )}
                  {b.status === "completed" && (
                    <span className="inline-flex items-center gap-1 text-success">
                      <Check className="size-3.5" /> Done
                    </span>
                  )}
                </span>
              </span>
              {b.status === "scheduled" && onSkip && (
                <Button variant="ghost" size="sm" onClick={() => onSkip(b)} aria-label={`Can't do ${b.title}`}>
                  Can&apos;t do it
                </Button>
              )}
              {b.status === "scheduled" && onFocus && (
                <Button
                  variant={current ? "default" : "outline"}
                  size="icon-sm"
                  onClick={() => onFocus(b)}
                  aria-label={`Focus on ${b.title}`}
                >
                  <Play />
                </Button>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function Time({ iso, timezone, className }: { iso: string; timezone: string; className?: string }) {
  return (
    <time dateTime={iso} className={cn("w-17 shrink-0 text-right font-mono text-xs text-muted-foreground", className)}>
      {time(iso, timezone)}
    </time>
  );
}
