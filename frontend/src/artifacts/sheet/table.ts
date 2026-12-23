import type { ChartData, ChartType } from "@/charts/ChartView";
import { toNumber } from "@/ui/GridEditor";

export type Cell = string | number | boolean | null | undefined;

export interface Area {
  startRow: number;
  endRow: number;
  startColumn: number;
  endColumn: number;
}

export interface SheetChart {
  sheet: string;
  type: ChartType;
  title: string;
  /** The names of the series are in the first row, and the categories in the first column. */
  range: Area;
}

const isBlank = (value: Cell) => value === null || value === undefined || value === "";
const numberOf = (value: Cell) => (typeof value === "number" ? value : typeof value === "string" ? toNumber(value) : null);

export function columnName(index: number): string {
  let name = "";
  for (let left = index + 1; left > 0; left = Math.floor((left - 1) / 26)) name = String.fromCharCode(65 + ((left - 1) % 26)) + name;
  return name;
}

export const areaName = (area: Area) => {
  const first = `${columnName(area.startColumn)}${area.startRow + 1}`;
  const last = `${columnName(area.endColumn)}${area.endRow + 1}`;
  return first === last ? first : `${first}:${last}`;
};

export function chartData(rows: Cell[][], { type, title }: Pick<SheetChart, "type" | "title">): ChartData {
  const [head = [], ...lines] = rows;
  const all = head.slice(1).map((name, index) => ({ name: String(name ?? ""), values: lines.map((row) => numberOf(row[index + 1])) }));
  // A column of words has nothing to draw. The Excel export leaves it out as well.
  const drawn = all.filter((one) => one.values.some((value) => value !== null));
  return {
    type,
    title,
    categories: lines.map((row) => String(row[0] ?? "")),
    series: drawn.length ? drawn : all,
  };
}

export const MEASURES = [
  ["sum", "Sum"],
  ["average", "Average"],
  ["count", "Count"],
  ["min", "Smallest"],
  ["max", "Largest"],
] as const;
export type Measure = (typeof MEASURES)[number][0];

export function measured(values: Cell[], measure: Measure): number | null {
  if (measure === "count") return values.filter((value) => !isBlank(value)).length;
  const numbers = values.map(numberOf).filter((value) => value !== null);
  if (!numbers.length) return null;
  if (measure === "min") return numbers.reduce((a, b) => Math.min(a, b));
  if (measure === "max") return numbers.reduce((a, b) => Math.max(a, b));
  const sum = numbers.reduce((a, b) => a + b, 0);
  // Adding decimal fractions leaves a tail such as 0.30000000000000004.
  return Number((measure === "sum" ? sum : sum / numbers.length).toPrecision(14));
}

const inOrder = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });

export interface Pivot {
  /** Columns of the table by their place. */
  row: number;
  column: number | null;
  value: number;
  measure: Measure;
}

/** A summary of a table whose first row has the names. It has totals of its own. */
export function pivot(rows: Cell[][], { row, column, value, measure }: Pivot): Cell[][] {
  const [head = [], ...all] = rows;
  const lines = all.filter((line) => line.some((cell) => !isBlank(cell)));
  const name = (cell: Cell) => (isBlank(cell) ? "(empty)" : String(cell));
  const across = column === null ? [] : [...new Set(lines.map((line) => name(line[column])))].toSorted(inOrder);
  const result = (some: Cell[][]) => measured(some.map((line) => line[value]), measure);
  const total = (some: Cell[][]) => [
    ...across.map((one) => {
      const part = some.filter((line) => name(line[column!]) === one);
      return part.length ? result(part) : null;
    }),
    result(some),
  ];
  const label = MEASURES.find(([id]) => id === measure)![1];
  const valueName = String(head[value] ?? "");
  const groups = Map.groupBy(lines, (line) => name(line[row]));
  return [
    [String(head[row] ?? ""), ...across, column === null ? `${label}: ${valueName}` : "Total"],
    ...[...groups.keys()].toSorted(inOrder).map((key) => [key, ...total(groups.get(key)!)]),
    ["Total", ...total(lines)],
  ];
}

export const CLEANING = [
  ["spaces", "Remove extra spaces"],
  ["numbers", "Turn numbers that are stored as text into numbers"],
  ["empty", "Remove empty rows"],
  ["duplicates", "Remove rows that appear twice"],
] as const;
export type Cleaning = (typeof CLEANING)[number][0];

export interface Cleaned {
  /** Cells that get another value. */
  cells: { row: number; column: number; value: string | number }[];
  /** Rows to remove, by their place in the table. */
  rows: number[];
  counts: Record<Cleaning, number>;
}

/** Finds what to clean and changes nothing. `isFormula` says which cells must stay as they are. */
export function clean(rows: Cell[][], wanted: ReadonlySet<Cleaning>, isFormula: (row: number, column: number) => boolean): Cleaned {
  const counts: Cleaned["counts"] = { spaces: 0, numbers: 0, empty: 0, duplicates: 0 };
  const cells: Cleaned["cells"] = [];
  const remove: number[] = [];
  const seen = new Set<string>();
  rows.forEach((line, row) => {
    if (line.every((value) => isBlank(value) || (typeof value === "string" && !value.trim()))) {
      if (!wanted.has("empty")) return;
      counts.empty += 1;
      remove.push(row);
      return;
    }
    const changed = line.map((value, column) => {
      if (typeof value !== "string" || isFormula(row, column)) return value;
      const tidy = value.replace(/[\s\u00a0]+/g, " ").trim();
      // A code such as 00123 would lose its zeros as a number.
      const number = wanted.has("numbers") && /\d/.test(tidy) && !/^0\d/.test(tidy) && !tidy.includes("%") ? toNumber(tidy) : null;
      if (number !== null) counts.numbers += 1;
      else if (wanted.has("spaces") && tidy !== value) counts.spaces += 1;
      else return value;
      cells.push({ row, column, value: number ?? tidy });
      return number ?? tidy;
    });
    const key = JSON.stringify(changed.map((value) => value ?? ""));
    if (wanted.has("duplicates") && seen.has(key)) {
      counts.duplicates += 1;
      remove.push(row);
    }
    seen.add(key);
  });
  const gone = new Set(remove);
  return { cells: cells.filter((cell) => !gone.has(cell.row)), rows: remove, counts };
}
