"use client";

import { cn } from "cn";
import { Download } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { DailyBars } from "@/components/app/bar-chart";
import { PageHeader } from "@/components/app/page-header";
import { Ring } from "@/components/app/ring";
import { ScoreLine } from "@/components/app/score-line";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { calendarDay, duration } from "@/lib/format";
import { downloadDays } from "@/lib/csv";
import { useSummary } from "@/services/queries";
import type { DayPoint } from "@/types/api";

const hourLabel = (hour: number) => `${hour % 12 || 12}${hour < 12 ? "am" : "pm"}`;

export default function AnalyticsPage() {
  const [days, setDays] = useState(7);
  const { data } = useSummary(days);
  if (!data) return <Skeleton className="mt-6 h-96 rounded-2xl" />;

  const best = data.hours.reduce((a, b) => (b.focus_minutes > a.focus_minutes ? b : a));
  const tickEvery = days === 7 ? 0 : days === 30 ? 4 : 13;
  const perDay = (value: (p: DayPoint) => number) =>
    data.trend.map((p) => ({
      label: calendarDay(p.day, days === 7 ? { weekday: "short" } : { day: "numeric", month: "short" }),
      name: calendarDay(p.day, { weekday: "short", day: "numeric", month: "short" }),
      value: value(p),
    }));
  const stats = [
    ["Tasks completed", data.tasks_completed],
    ["Still to do", data.tasks_pending],
    ["Completion rate", data.completion_rate === null ? "–" : `${Math.round(data.completion_rate * 100)}%`],
    ["Focus time", duration(data.focus_minutes)],
    ["Break time", duration(data.break_minutes)],
    ["Streak", `${data.streak_days} ${data.streak_days === 1 ? "day" : "days"}`],
  ] as const;

  return (
    <>
      <PageHeader title="Progress">
        <Button variant="outline" nativeButton={false} render={<Link href="/review" />}>
          Review your week
        </Button>
        <Button variant="outline" onClick={() => downloadDays(data.trend)}>
          <Download /> CSV
        </Button>
        <Tabs value={days} onValueChange={(v) => setDays(Number(v))}>
          <TabsList>
            <TabsTrigger value={7}>7 days</TabsTrigger>
            <TabsTrigger value={30}>30 days</TabsTrigger>
            <TabsTrigger value={90}>90 days</TabsTrigger>
          </TabsList>
        </Tabs>
      </PageHeader>
      <DayScore today={data.today} yesterday={data.trend.at(-2)} />
      <dl className="panel grid grid-cols-2 gap-x-4 gap-y-6 p-6 sm:grid-cols-3 lg:grid-cols-6">
        {stats.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className="mt-1 text-3xl font-semibold tracking-tight">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <div className="grid empty:hidden lg:col-span-2">
          <ScoreLine summary={data} />
        </div>
        <DailyBars title="Tasks completed" unit="done" tickEvery={tickEvery} data={perDay((p) => p.tasks_completed)} />
        <DailyBars title="Focus time" unit="min" tickEvery={tickEvery} data={perDay((p) => p.focus_minutes)} />
        <div className="grid lg:col-span-2">
          <DailyBars
            title={best.focus_minutes ? `You focus most around ${hourLabel(best.hour)}` : "When you focus"}
            unit="min"
            tickEvery={3}
            data={data.hours.map((h) => ({
              label: hourLabel(h.hour),
              name: `${hourLabel(h.hour)} to ${hourLabel((h.hour + 1) % 24)}`,
              value: h.focus_minutes,
            }))}
          />
        </div>
      </div>
    </>
  );
}

/** How much of the day's plan is done, out of 100. Null when nothing was planned. */
const score = (day?: DayPoint) => (day?.completion_rate == null ? null : Math.round(day.completion_rate * 100));

/** Today's score, and how it compares with yesterday. A lower one is not called a loss, because the day is not over. */
function DayScore({ today, yesterday }: { today: DayPoint; yesterday?: DayPoint }) {
  const now = score(today);
  const before = score(yesterday);
  const better = now !== null && before !== null && now > before;
  return (
    <section className="mb-6 flex items-center gap-6 rounded-3xl bg-[linear-gradient(135deg,oklch(0.29_0.13_298),oklch(0.18_0.05_298))] p-6 text-white">
      <Ring value={(now ?? 0) / 100} className="size-32 shrink-0 [&_circle:first-of-type]:stroke-white/12">
        <p className="text-3xl font-semibold">{now ?? "–"}</p>
        <p className="text-xs text-white/70">Score</p>
      </Ring>
      <div className="grid justify-items-start gap-1.5">
        <p className="text-sm text-white/70">{calendarDay(today.day, { weekday: "short", day: "numeric", month: "short" })}</p>
        <h2 className="text-xl font-semibold">Today&apos;s score</h2>
        <p className="text-sm text-white/80">
          {now === null
            ? "Plan your day to get a score."
            : `${today.tasks_completed} of ${today.tasks_planned} tasks done, ${duration(today.focus_minutes)} of focus`}
        </p>
        {before !== null && (
          <p className={cn("rounded-full bg-white/12 px-3 py-1 text-sm font-medium", better && "bg-emerald-400/15 text-emerald-300")}>
            {better ? `+${now - before} from yesterday` : now === before ? "Same as yesterday" : `Yesterday: ${before}`}
          </p>
        )}
      </div>
    </section>
  );
}
