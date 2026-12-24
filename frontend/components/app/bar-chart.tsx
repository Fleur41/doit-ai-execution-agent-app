"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface Props {
  title: string;
  unit: string;
  data: { label: string; name: string; value: number }[];
  tickEvery?: number;
}

/** A single series in one hue: hover for exact values, or open the table. */
export function DailyBars({ title, unit, data, tickEvery = 0 }: Props) {
  const empty = data.every((d) => d.value === 0);
  return (
    <section className="panel min-w-0 p-5">
      <h2 className="font-semibold">{title}</h2>
      {empty ? (
        <p className="grid h-52 place-items-center text-sm text-muted-foreground">Nothing recorded in this period yet.</p>
      ) : (
        <>
          <div className="mt-4 h-52" aria-hidden>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data} margin={{ top: 4, right: 0, bottom: 0, left: -20 }} accessibilityLayer={false}>
                <CartesianGrid vertical={false} stroke="var(--border)" />
                <XAxis
                  dataKey="label"
                  interval={tickEvery}
                  tickLine={false}
                  axisLine={{ stroke: "var(--border)" }}
                  tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
                />
                <YAxis
                  allowDecimals={false}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: "var(--muted-foreground)", fontSize: 12 }}
                />
                <Tooltip
                  cursor={{ fill: "var(--muted)", stroke: "none" }}
                  content={({ active, payload }) =>
                    active && payload?.length ? (
                      <div className="rounded-lg border bg-popover px-3 py-2 text-sm shadow-md">
                        <p className="text-muted-foreground">{payload[0].payload.name}</p>
                        <p className="font-medium">
                          {payload[0].payload.value} {unit}
                        </p>
                      </div>
                    ) : null
                  }
                />
                <Bar dataKey="value" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <details className="mt-2 text-sm">
            <summary className="cursor-pointer text-muted-foreground">Show as table</summary>
            <table className="mt-2 w-full">
              <tbody>
                {data
                  .filter((d) => d.value)
                  .map((d) => (
                    <tr key={d.name} className="border-t">
                      <th scope="row" className="py-1.5 text-left font-normal text-muted-foreground">
                        {d.name}
                      </th>
                      <td className="text-right tabular-nums">
                        {d.value} {unit}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </section>
  );
}
