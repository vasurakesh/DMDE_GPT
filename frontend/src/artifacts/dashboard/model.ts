import type { ChartData, ChartType } from "@/charts/ChartView";
import { toNumber } from "@/ui/GridEditor";

import { type Cell, type Measure, measured, MEASURES } from "../sheet/table";

export type Value = string | number | null;

export interface Data {
  id: string;
  name: string;
  columns: { name: string; type: "number" | "text" }[];
  rows: Value[][];
  /** The spreadsheet that it was taken from. */
  from?: { artifact: string; sheet: string };
}

export interface Widget {
  id: string;
  type: "stat" | "chart" | "table" | "text";
  title: string;
  data?: string;
  size: "small" | "medium" | "wide";
  value?: string;
  measure?: Measure;
  chart?: ChartType;
  group?: string;
  columns?: string[];
  text?: string;
}

export interface Filter {
  data: string;
  column: string;
}

export interface DashboardContent {
  data: Data[];
  widgets: Widget[];
  filters: Filter[];
}

/** What is chosen in the filters now. It belongs to the person who looks, so it is not saved. */
export type Chosen = Record<string, string>;
export const filterKey = ({ data, column }: Filter) => `${data}/${column}`;

export const newId = () => crypto.randomUUID().replaceAll("-", "").slice(0, 12);

export const nameOf = (value: Value | undefined) => (value === null || value === undefined || value === "" ? "(empty)" : String(value));
const indexOf = (data: Data, column: string | undefined) => Math.max(0, data.columns.findIndex((one) => one.name === column));

export function filtered(data: Data, chosen: Chosen): Value[][] {
  const active = data.columns.flatMap(({ name }, index) => {
    const wanted = chosen[filterKey({ data: data.id, column: name })];
    return wanted === undefined ? [] : [{ index, wanted }];
  });
  return active.length ? data.rows.filter((row) => active.every(({ index, wanted }) => nameOf(row[index]) === wanted)) : data.rows;
}

export const valuesOf = (data: Data, column: string) =>
  [...new Set(data.rows.map((row) => nameOf(row[indexOf(data, column)])))].toSorted((a, b) => a.localeCompare(b, undefined, { numeric: true }));

export const statOf = (widget: Widget, data: Data, rows: Value[][]) => measured(rows.map((row) => row[indexOf(data, widget.value)]), widget.measure ?? "sum");

export const measureName = (widget: Widget) => {
  const label = MEASURES.find(([id]) => id === widget.measure)?.[1] ?? "Sum";
  return `${label} of ${widget.value}`;
};

/** Groups stay in the order of the table, so that months do too. */
export function chartOf(widget: Widget, data: Data, rows: Value[][]): ChartData {
  const groups = Map.groupBy(rows, (row) => nameOf(row[indexOf(data, widget.group)]));
  return {
    type: widget.chart ?? "bar",
    categories: [...groups.keys()],
    series: [{ name: measureName(widget), values: [...groups.values()].map((some) => statOf(widget, data, some)) }],
  };
}

/** Rows of text or numbers with the names in the first one. The server decides about types in the same way. */
export function toData(name: string, table: Cell[][], old?: Data): Data {
  const lines = table.filter((row) => row.some((cell) => cell !== null && cell !== undefined && String(cell).trim() !== ""));
  const [head = [], ...rows] = lines;
  const width = Math.max(1, ...lines.map((row) => row.length));
  const names: string[] = [];
  for (let index = 0; index < width; index += 1) {
    const wanted = String(head[index] ?? "").trim() || `Column ${index + 1}`;
    let free = wanted;
    for (let n = 2; names.includes(free); n += 1) free = `${wanted} ${n}`;
    names.push(free);
  }
  const plain = rows.map((row) => names.map((_, index) => row[index] ?? ""));
  const columns = names.map((column, index) => {
    const filledIn = plain.map((row) => row[index]).filter((cell) => String(cell).trim() !== "");
    const numbers = filledIn.filter((cell) => typeof cell === "number" || (typeof cell === "string" && toNumber(cell) !== null)).length;
    return { name: column, type: numbers > 0 && numbers >= 0.8 * filledIn.length ? ("number" as const) : ("text" as const) };
  });
  const value = (cell: Cell, type: string): Value => {
    if (typeof cell === "number") return cell;
    if (typeof cell === "boolean") return cell ? "Yes" : "No";
    const text = String(cell ?? "").trim();
    return (type === "number" ? toNumber(text) : null) ?? (text || null);
  };
  return { ...old, id: old?.id ?? newId(), name, columns, rows: plain.map((row) => row.map((cell, index) => value(cell, columns[index]!.type))) };
}

export const toRows = (data: Data): string[][] => [data.columns.map((one) => one.name), ...data.rows.map((row) => row.map((cell) => String(cell ?? "")))];

interface SheetData {
  id: string;
  name: string;
  rows: Cell[][];
}

/** The tables in the content of a spreadsheet, one for each sheet with something in it. */
export function sheetsOf(workbook: { sheetOrder?: string[]; sheets?: Record<string, unknown> }): SheetData[] {
  return (workbook.sheetOrder ?? []).flatMap((id) => {
    const sheet = workbook.sheets?.[id] as { name?: string; cellData?: Record<string, Record<string, { v?: Cell; t?: number }>> } | undefined;
    const lines = Object.entries(sheet?.cellData ?? {});
    const rows: Cell[][] = [];
    for (const [y, cells] of lines) {
      for (const [x, cell] of Object.entries(cells)) {
        if (cell?.v === null || cell?.v === undefined || cell.v === "") continue;
        // The spreadsheet keeps yes and no as 1 and 0.
        (rows[Number(y)] ??= [])[Number(x)] = cell.t === 3 ? Boolean(cell.v) : cell.v;
      }
    }
    const table = Array.from(rows, (row) => Array.from(row ?? [], (cell) => cell ?? null));
    return table.length ? [{ id, name: sheet?.name ?? id, rows: table }] : [];
  });
}
