"use client";

import { useState } from "react";

import { DailyBars } from "@/components/app/bar-chart";
import { PageHeader } from "@/components/app/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { calendarDay, duration } from "@/lib/format";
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
    ["Streak", `${data.streak_days} ${data.streak_days === 1 ? "day" : "days"}`],
  ] as const;

  return (
    <>
      <PageHeader title="Progress">
        <Tabs value={days} onValueChange={(v) => setDays(Number(v))}>
          <TabsList>
            <TabsTrigger value={7}>7 days</TabsTrigger>
            <TabsTrigger value={30}>30 days</TabsTrigger>
            <TabsTrigger value={90}>90 days</TabsTrigger>
          </TabsList>
        </Tabs>
      </PageHeader>
      <dl className="panel grid grid-cols-2 gap-x-4 gap-y-6 p-6 sm:grid-cols-3 lg:grid-cols-5">
        {stats.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className="mt-1 text-3xl font-semibold tracking-tight">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-6 grid items-start gap-6 lg:grid-cols-2">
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
