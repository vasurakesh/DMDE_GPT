import { describe, expect, it } from "vitest";

import { areaName, chartData, clean, type Cleaning, columnName, pivot } from "./table";

const COSTS = [
  ["Month", "Team", "Cost"],
  ["Jan", "North", 10],
  ["Jan", "South", 5],
  ["Feb", "North", 0.1],
  ["Feb", "North", 0.2],
];

it("names columns and areas as spreadsheets do", () => {
  expect([0, 25, 26, 701, 702].map(columnName)).toEqual(["A", "Z", "AA", "ZZ", "AAA"]);
  expect(areaName({ startRow: 0, endRow: 4, startColumn: 0, endColumn: 2 })).toBe("A1:C5");
  expect(areaName({ startRow: 2, endRow: 2, startColumn: 1, endColumn: 1 })).toBe("B3");
});

describe("a summary", () => {
  it("adds up each group", () => {
    expect(pivot(COSTS, { row: 0, column: null, value: 2, measure: "sum" })).toEqual([
      ["Month", "Sum: Cost"],
      ["Feb", 0.3],
      ["Jan", 15],
      ["Total", 15.3],
    ]);
  });
  it("splits the groups by a second column, and leaves a gap where there is nothing", () => {
    expect(pivot(COSTS, { row: 0, column: 1, value: 2, measure: "max" })).toEqual([
      ["Month", "North", "South", "Total"],
      ["Feb", 0.2, null, 0.2],
      ["Jan", 10, 5, 10],
      ["Total", 10, 5, 10],
    ]);
  });
});

it("reads the names of a chart from the first row and column", () => {
  expect(chartData([["", "A"], ["x", 1], ["y", "2.5"], ["z", null]], { type: "bar", title: "T" })).toEqual({
    type: "bar",
    title: "T",
    categories: ["x", "y", "z"],
    series: [{ name: "A", values: [1, 2.5, null] }],
  });
});

describe("cleaning", () => {
  const all = new Set<Cleaning>(["spaces", "numbers", "empty", "duplicates"]);
  it("finds what is wrong", () => {
    const rows = [["Name", "Code", "Cost"], [" Ann  Lee ", "00123", "1,200"], ["", " ", null], ["Ann Lee", "00123", 1200]];
    const found = clean(rows, all, () => false);
    expect(found.counts).toEqual({ spaces: 1, numbers: 1, empty: 1, duplicates: 1 });
    expect(found.rows).toEqual([2, 3]);
    expect(found.cells).toEqual([
      { row: 1, column: 0, value: "Ann Lee" },
      { row: 1, column: 2, value: 1200 },
    ]);
  });
  it("leaves formulas and dates alone", () => {
    expect(clean([[" 5 ", "2026-12-22", "10%"]], all, (_row, column) => column === 0).cells).toEqual([]);
  });
});

test("a chart leaves out a column of words", () => {
  const made = chartData([["Month", "Team", "Cost"], ["Jan", "North", 1], ["Feb", "South", 2]], { type: "bar", title: "" });
  expect(made.series).toEqual([{ name: "Cost", values: [1, 2] }]);
});
