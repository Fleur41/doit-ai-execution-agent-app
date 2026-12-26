"use client";

import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { calendarDay } from "@/lib/format";
import type { Summary } from "@/types/api";

const percent = (rate: number) => Math.round(rate * 100);

/** The score of each finished day as a line. Today is left out: it would only pull the score down until its work is done. */
export function ScoreLine({ summary }: { summary: Summary }) {
  const finished = summary.trend.slice(0, -1);
  const data = finished.map((p) => ({
    label: calendarDay(p.day, { day: "numeric", month: "short" }),
    name: calendarDay(p.day, { weekday: "short", day: "numeric", month: "short" }),
    score: p.completion_rate === null ? null : percent(p.completion_rate),
  }));
  const scored = data.filter((d) => d.score !== null);
  if (scored.length < 2) return null;

  const planned = finished.reduce((sum, p) => sum + p.tasks_planned, 0);
  const done = finished.reduce((sum, p) => sum + p.tasks_completed, 0);
  const before = summary.previous_completion_rate;
  const change = before == null || !planned ? null : percent(done / planned) - percent(before);

  return (
    <section className="panel min-w-0 p-5">
      <h2 className="font-semibold">Daily score</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        {change !== null &&
          (change === 0
            ? `The same as in the ${summary.days} days before. `
            : `${change > 0 ? `+${change}` : `−${-change}`} points compared with the ${summary.days} days before. `)}
        Today counts from tomorrow.
      </p>
      <div className="mt-4 h-52" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }} accessibilityLayer={false}>
            <defs>
              <linearGradient id="score-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.28} />
                <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="label"
              interval="preserveStartEnd"
              minTickGap={32}
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
              tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
            />
            <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tickLine={false} axisLine={false} tick={{ fill: "var(--muted-foreground)", fontSize: 12 }} />
            <Tooltip
              cursor={{ stroke: "var(--border)" }}
              content={({ active, payload }) =>
                active && payload?.length ? (
                  <div className="rounded-lg border bg-popover px-3 py-2 text-sm shadow-md">
                    <p className="text-muted-foreground">{payload[0].payload.name}</p>
                    <p className="font-medium">{payload[0].payload.score}</p>
                  </div>
                ) : null
              }
            />
            <Area
              dataKey="score"
              type="linear"
              connectNulls
              stroke="var(--chart-1)"
              strokeWidth={2}
              fill="url(#score-fill)"
              dot={false}
              activeDot={{ r: 5, stroke: "var(--card)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted-foreground">Show as table</summary>
        <table className="mt-2 w-full">
          <tbody>
            {scored.map((d) => (
              <tr key={d.name} className="border-t">
                <th scope="row" className="py-1.5 text-left font-normal text-muted-foreground">
                  {d.name}
                </th>
                <td className="text-right tabular-nums">{d.score}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
