import { fillDays } from "./UsageChart";

test("days without answers count as zero", () => {
  const days = fillDays([{ day: "2026-12-20", requests: 4, tokens: 9 }], new Date("2026-12-22T10:00:00Z"));
  expect(days).toHaveLength(14);
  expect(days.at(-1)).toEqual({ day: "2026-12-22", requests: 0, tokens: 0 });
  expect(days.at(-3)?.requests).toBe(4);
});
