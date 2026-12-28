"use client";

import { cn } from "cn";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { JoinLink } from "@/components/app/join-link";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { calendarDay, eventsOn, shiftDay, time, weekStart } from "@/lib/format";
import { useMeetings, usePlannerWeek } from "@/services/queries";
import type { CalendarEvent, WeekDay } from "@/types/api";

interface Props {
  day: string;
  today: string;
  timezone: string;
  now: number;
  onPick: (day: string) => void;
  /** Another week, by one of its days. */
  onMove: (day: string) => void;
}

/** Seven days side by side, with what is planned, due and in the calendar. On a phone it scrolls sideways. */
export function WeekView({ day, today, timezone, now, onPick, onMove }: Props) {
  const start = weekStart(day);
  const { data: week } = usePlannerWeek(start);
  const { data: events = [] } = useMeetings();
  if (!week) return <Skeleton className="h-96 rounded-2xl" />;
  const end = shiftDay(start, 6);
  return (
    <section aria-label="Week">
      <div className="mb-3 flex items-center gap-2">
        <Button variant="ghost" size="icon" aria-label="Previous week" onClick={() => onMove(shiftDay(start, -7))}>
          <ChevronLeft />
        </Button>
        <h2 aria-live="polite" className="font-semibold">
          {calendarDay(start, { day: "numeric", month: "short" })} to {calendarDay(end, { day: "numeric", month: "short", year: "numeric" })}
        </h2>
        <Button variant="ghost" size="icon" aria-label="Next week" onClick={() => onMove(shiftDay(start, 7))}>
          <ChevronRight />
        </Button>
        {(today < start || today > end) && (
          <Button variant="ghost" size="sm" onClick={() => onMove(today)}>
            This week
          </Button>
        )}
      </div>
      <div className="-mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-2 lg:mx-0 lg:grid lg:grid-cols-7 lg:px-0">
        {week.map((d) => (
          <section key={d.day} className={cn("panel min-h-80 w-44 shrink-0 snap-start p-2 lg:w-auto", d.day === today && "border-primary")}>
            <button
              onClick={() => onPick(d.day)}
              aria-label={`Open ${calendarDay(d.day, { weekday: "long", day: "numeric", month: "long" })}`}
              className={cn("mb-2 flex w-full items-baseline gap-2 rounded-xl px-2 py-1.5 hover:bg-muted", d.day === today && "text-primary")}
            >
              <span className="text-lg font-semibold">{calendarDay(d.day, { day: "numeric" })}</span>
              <span className="text-xs">{d.day === today ? "Today" : calendarDay(d.day, { weekday: "short" })}</span>
            </button>
            <ul className="grid gap-1.5">
              {items(d, eventsOn(events, d.day, timezone), timezone).map((i) => (
                <li
                  key={i.key}
                  className={cn("rounded-lg border-l-3 bg-secondary px-2 py-1.5 text-xs", i.color, i.over && "opacity-60")}
                >
                  <span className="block text-muted-foreground">{i.when}</span>
                  <span className={cn("block font-medium wrap-anywhere", i.done && "line-through")}>{i.title}</span>
                  {i.ends > now && <JoinLink link={i.link} title={i.title} />}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </section>
  );
}

function items(d: WeekDay, events: CalendarEvent[], timezone: string) {
  const none = { link: "", ends: 0, done: false, over: false };
  return [
    ...events.map((e) => ({
      ...none, key: `e${e.title}${e.starts_at}`, at: e.all_day ? 0 : Date.parse(e.starts_at), title: e.title, link: e.link,
      when: e.all_day ? "All day" : time(e.starts_at, timezone), color: "border-chart-2", ends: Date.parse(e.ends_at),
    })),
    ...d.blocks.map((b) => ({
      ...none, key: `b${b.starts_at}`, at: Date.parse(b.starts_at), title: b.title, done: b.status === "completed",
      when: `${time(b.starts_at, timezone)}${b.status === "missed" ? " · missed" : ""}`, color: "border-primary", over: b.status !== "scheduled",
    })),
    ...d.due.map((t) => ({
      ...none, key: `t${t.id}`, at: Date.parse(t.deadline), title: t.title, done: t.status === "completed",
      when: `Due ${time(t.deadline, timezone)}`, color: "border-warning", over: t.status === "completed",
    })),
  ].sort((a, b) => a.at - b.at);
}
