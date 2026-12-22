import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { Schema } from "@/api/client";

type Day = Schema["DayUsage"];

const shortDate = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", timeZone: "UTC" });

/** The last 14 days, with a zero for each day that had no answers. */
export function fillDays(days: Day[], today = new Date()): Day[] {
  const byDay = new Map(days.map((d) => [d.day, d]));
  return Array.from({ length: 14 }, (_, index) => {
    const day = new Date(today.getTime() - (13 - index) * 86_400_000).toISOString().slice(0, 10);
    return byDay.get(day) ?? { day, requests: 0, tokens: 0 };
  });
}

export default function UsageChart({ days }: { days: Day[] }) {
  const label = (day: unknown) => shortDate.format(new Date(String(day)));
  const tick = { fill: "var(--muted)", fontSize: 12 };
  return (
    <ResponsiveContainer>
      <BarChart data={fillDays(days)} margin={{ top: 4, right: 0, bottom: 0, left: -16 }} accessibilityLayer>
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis dataKey="day" tickFormatter={label} tick={tick} tickLine={false} axisLine={{ stroke: "var(--line)" }} />
        <YAxis allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ fill: "var(--hover)" }}
          labelFormatter={label}
          formatter={(value) => [Number(value).toLocaleString(), "Answers"]}
          contentStyle={{ background: "var(--raised)", border: "1px solid var(--line)", borderRadius: 8 }}
          itemStyle={{ color: "var(--ink)" }}
        />
        <Bar dataKey="requests" fill="var(--accent)" radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
