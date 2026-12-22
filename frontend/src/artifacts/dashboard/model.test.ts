import { describe, expect, it } from "vitest";

import { chartOf, type Data, filtered, filterKey, sheetsOf, statOf, toData, valuesOf, type Widget } from "./model";

const data: Data = toData("Costs", [
  ["Month", "Team", "Cost"],
  ["Mar", "North", "1,000"],
  ["Mar", "South", "50"],
  ["Apr", "North", ""],
  ["", "", ""],
]);
const chart: Widget = { id: "w", type: "chart", title: "", size: "medium", chart: "bar", group: "Month", value: "Cost", measure: "sum" };

describe("data for a dashboard", () => {
  it("finds the types of the columns and skips empty rows", () => {
    expect(data.columns.map((one) => one.type)).toEqual(["text", "text", "number"]);
    expect(data.rows).toEqual([
      ["Mar", "North", 1000],
      ["Mar", "South", 50],
      ["Apr", "North", null],
    ]);
  });
  it("gives every column a name of its own", () => {
    expect(toData("", [["A", "A", ""], ["1", "2", "3"]]).columns.map((one) => one.name)).toEqual(["A", "A 2", "Column 3"]);
  });
  it("takes the tables out of a spreadsheet", () => {
    const workbook = {
      sheetOrder: ["b", "a"],
      sheets: { a: { name: "Empty", cellData: {} }, b: { name: "Data", cellData: { 0: { 0: { v: "Done" } }, 2: { 0: { v: 1, t: 3 }, 1: { v: 7 } } } } },
    };
    expect(sheetsOf(workbook)).toEqual([{ id: "b", name: "Data", rows: [["Done"], [], [true, 7]] }]);
  });
});

describe("widgets", () => {
  it("keep the order of the table, and show a gap for a group without figures", () => {
    expect(chartOf(chart, data, data.rows)).toMatchObject({ categories: ["Mar", "Apr"], series: [{ name: "Sum of Cost", values: [1050, null] }] });
  });
  it("follow the filters", () => {
    const rows = filtered(data, { [filterKey({ data: data.id, column: "Team" })]: "South" });
    expect(statOf(chart, data, rows)).toBe(50);
    expect(valuesOf(data, "Team")).toEqual(["North", "South"]);
  });
});
