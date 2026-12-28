"use client";

import { cn } from "cn";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AlsoOn, MonthCalendar } from "@/components/app/month-calendar";
import { PageHeader } from "@/components/app/page-header";
import { LivePlan, ProposalCard, RecoveryBanner, Warnings } from "@/components/app/plan-cards";
import { WeekView } from "@/components/app/week-view";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useNow } from "@/hooks/use-now";
import { useUser } from "@/hooks/use-user";
import { calendarDay, dayKey, duration, fromLocalInput, shiftDay } from "@/lib/format";
import { usePlanDay, useProposePlan } from "@/services/queries";

export default function PlannerPage() {
  return (
    <Suspense>
      <Planner />
    </Suspense>
  );
}

function Planner() {
  const { timezone, work_start } = useUser().preferences;
  const now = useNow(60_000);
  const router = useRouter();
  const today = dayKey(new Date(now), timezone);
  const params = useSearchParams();
  const requested = params.get("day");
  const day = requested && /^\d{4}-\d{2}-\d{2}$/.test(requested) ? requested : today;
  const shown = params.get("month"); // the month that is open, if any
  const month = shown && /^\d{4}-(0[1-9]|1[0-2])$/.test(shown) ? shown : null;
  const weekly = !month && params.get("view") === "week";
  const showWeek = (d: string) => router.replace(`/planner?day=${d}&view=week`, { scroll: false });
  const show = (d: string, m: string | null) => router.replace(`/planner?day=${d}${m ? `&month=${m}` : ""}`, { scroll: false });
  const { data, isPending } = usePlanDay(day);
  const [asking, setAsking] = useState(false);
  const propose = useProposePlan();
  const week = Array.from({ length: 7 }, (_, i) => shiftDay(today, i - 1));
  if (!week.includes(day)) week.push(day);

  const build = (minutes: number) =>
    propose.mutate(
      {
        available_minutes: minutes,
        start_at: day === today ? new Date().toISOString() : fromLocalInput(`${day}T${work_start.slice(0, 5)}`, timezone),
      },
      { onSuccess: () => setAsking(false) },
    );

  return (
    <>
      <PageHeader title="Planner">
        <Tabs
          value={month ? "month" : weekly ? "week" : "day"}
          onValueChange={(v) => (v === "week" ? showWeek(day) : show(day, v === "month" ? day.slice(0, 7) : null))}
        >
          <TabsList aria-label="View">
            <TabsTrigger value="day">Day</TabsTrigger>
            <TabsTrigger value="week">Week</TabsTrigger>
            <TabsTrigger value="month">Month</TabsTrigger>
          </TabsList>
        </Tabs>
        {!weekly && day >= today && <Button onClick={() => setAsking(true)}>{data?.active ? "Plan again" : "Plan this day"}</Button>}
      </PageHeader>
      {weekly && <WeekView day={day} today={today} timezone={timezone} now={now} onPick={(d) => show(d, null)} onMove={showWeek} />}
      {!month && !weekly && (
        <nav aria-label="Choose a day" className="mb-6 flex gap-2 overflow-x-auto pb-1">
          {week.map((d) => (
            <button
              key={d}
              onClick={() => show(d, null)}
              aria-current={d === day ? "date" : undefined}
              aria-label={calendarDay(d, { weekday: "long", day: "numeric", month: "long" })}
              className={cn(
                "grid min-w-14 justify-items-center rounded-2xl px-3 py-2.5 text-muted-foreground hover:bg-muted",
                d === day && "fill-accent-gradient text-primary-foreground hover:text-primary-foreground",
              )}
            >
              <span className="text-xs">{d === today ? "Today" : calendarDay(d, { weekday: "short" })}</span>
              <span className="text-lg font-semibold">{calendarDay(d, { day: "numeric" })}</span>
            </button>
          ))}
        </nav>
      )}

      {!weekly && <div className={cn("grid items-start gap-6", month && "xl:grid-cols-[23rem_minmax(0,1fr)]")}>
        {month && (
          <MonthCalendar
            month={month} today={today} day={day} timezone={timezone}
            onPick={(d) => show(d, d.slice(0, 7))} onMonth={(m) => show(day, m)}
          />
        )}
        <div className="grid max-w-3xl gap-6">
          <AlsoOn day={day} timezone={timezone} />
          {isPending && <Skeleton className="h-80 rounded-2xl" />}
          {data && (
            <>
              {!data.proposal && <RecoveryBanner missed={data.missed} />}
              {data.proposal && <ProposalCard key={data.proposal.id} plan={data.proposal} />}
              {data.active ? (
                <section className="grid gap-4">
                  {data.proposal && <h2 className="text-lg font-semibold">Your current plan</h2>}
                  <LivePlan plan={data.active} />
                  <Warnings items={data.active.warnings} />
                </section>
              ) : (
                !data.proposal && (
                  <p className="panel p-10 text-center text-muted-foreground">
                    {day < today ? "Nothing was planned for this day." : "Nothing planned yet. DOIT can arrange your open tasks into this day."}
                  </p>
                )
              )}
            </>
          )}
        </div>
      </div>}

      <Dialog open={asking} onOpenChange={setAsking}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>How much time do you have?</DialogTitle>
            <DialogDescription>Breaks are included. You&apos;ll see the plan before anything changes.</DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-3 gap-2">
            {[60, 120, 180, 240, 360, 480].map((m) => (
              <Button key={m} variant="outline" size="lg" disabled={propose.isPending} onClick={() => build(m)}>
                {duration(m)}
              </Button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
