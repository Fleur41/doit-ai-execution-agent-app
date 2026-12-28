"use client";

import { cn } from "cn";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { JoinLink } from "@/components/app/join-link";
import { Button } from "@/components/ui/button";
import { calendarDay, dayKey, eventsOn, monthGrid, shiftMonth, time } from "@/lib/format";
import { useDayMarks, useMeetings, useTasks } from "@/services/queries";

const DOTS = [
  ["bg-primary", "Planned"],
  ["bg-warning", "Due"],
  ["bg-chart-2", "Meeting"],
] as const;

interface Props {
  month: string;
  today: string;
  day: string;
  timezone: string;
  onPick: (day: string) => void;
  onMonth: (month: string) => void;
}

/** A whole month. Dots show what is on a day: planned work, deadlines and meetings. */
export function MonthCalendar({ month, today, day, timezone, onPick, onMonth }: Props) {
  const days = monthGrid(month);
  const { data: marks } = useDayMarks(days[0], days[days.length - 1]);
  const { data: events = [] } = useMeetings();
  const marked = new Map(marks?.map((m) => [m.day, m]));

  return (
    <section aria-label="Month" className="panel p-4">
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="icon" aria-label="Previous month" onClick={() => onMonth(shiftMonth(month, -1))}>
          <ChevronLeft />
        </Button>
        <h2 aria-live="polite" className="font-semibold">
          {calendarDay(`${month}-01`, { month: "long", year: "numeric" })}
        </h2>
        <Button variant="ghost" size="icon" aria-label="Next month" onClick={() => onMonth(shiftMonth(month, 1))}>
          <ChevronRight />
        </Button>
      </div>
      <div className="mt-3 grid grid-cols-7 justify-items-center gap-y-1">
        {days.slice(0, 7).map((d) => (
          <span key={d} aria-hidden className="pb-1 text-xs font-medium text-muted-foreground">
            {calendarDay(d, { weekday: "narrow" })}
          </span>
        ))}
        {days.map((d) => {
          const mark = marked.get(d);
          const counts = [mark?.planned ?? 0, mark?.due ?? 0, eventsOn(events, d, timezone).length];
          const said = [`${counts[0]} planned`, `${counts[1]} due`, `${counts[2]} ${counts[2] === 1 ? "meeting" : "meetings"}`];
          return (
            <button
              key={d}
              onClick={() => onPick(d)}
              aria-pressed={d === day}
              aria-current={d === today ? "date" : undefined}
              aria-label={[calendarDay(d, { weekday: "long", day: "numeric", month: "long" }), ...said.filter((_, i) => counts[i])].join(", ")}
              className={cn(
                "grid size-11 content-center justify-items-center gap-0.5 rounded-full text-sm font-medium hover:bg-muted",
                !d.startsWith(month) && "text-muted-foreground/60",
                d === today && "font-bold ring-1 ring-primary",
                d === day && "fill-accent-gradient font-bold text-white",
              )}
            >
              {calendarDay(d, { day: "numeric" })}
              <span className="flex h-1.5 gap-0.5">
                {DOTS.map(([color], i) => counts[i] > 0 && <span key={color} className={cn("size-1.5 rounded-full", d === day ? "bg-white" : color)} />)}
              </span>
            </button>
          );
        })}
      </div>
      <div className="mt-3 flex h-8 items-center gap-4 text-xs text-muted-foreground">
        {DOTS.map(([color, label]) => (
          <span key={label} className="flex items-center gap-1.5">
            <span className={cn("size-1.5 rounded-full", color)} />
            {label}
          </span>
        ))}
        {(day !== today || !today.startsWith(month)) && (
          <Button variant="ghost" size="sm" className="ml-auto" onClick={() => onPick(today)}>
            Today
          </Button>
        )}
      </div>
    </section>
  );
}

/** Deadlines and meetings of the chosen day, which its plan does not show. */
export function AlsoOn({ day, timezone }: { day: string; timezone: string }) {
  const { data: events = [] } = useMeetings();
  const { data: tasks } = useTasks("open");
  const rows = [
    ...eventsOn(events, day, timezone).map((e) => ({
      key: e.title + e.starts_at, color: "bg-chart-2", when: e.all_day ? "All day" : time(e.starts_at, timezone), title: e.title, link: e.link,
    })),
    ...(tasks?.items ?? []).flatMap((t) =>
      t.deadline && dayKey(new Date(t.deadline), timezone) === day
        ? [{ key: t.id, color: "bg-warning", when: `Due ${time(t.deadline, timezone)}`, title: t.title, link: "" }]
        : [],
    ),
  ];
  if (!rows.length) return null;
  return (
    <ul aria-label="Also on this day" className="panel grid gap-3 p-5 text-sm">
      {rows.map((r) => (
        <li key={r.key} className="flex items-center gap-3">
          <span className={cn("size-1.5 shrink-0 rounded-full", r.color)} />
          <span className="w-24 shrink-0 text-muted-foreground">{r.when}</span>
          <span className="min-w-0 flex-1 font-medium">{r.title}</span>
          <JoinLink link={r.link} title={r.title} />
        </li>
      ))}
    </ul>
  );
}
