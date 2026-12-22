import { type FormEvent, useMemo, useState } from "react";

import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { SelectField } from "@/ui/Field";

import { selectedTable, type Workbook } from "./SheetEditor";
import { type Cell, columnName, MEASURES, type Measure, pivot } from "./table";

const PREVIEW = 6;
const MOST_COLUMNS = 200;

/** Writes the rows of a table into a sheet of its own, with a name that is still free. */
export function newSheet(workbook: Workbook, name: string, rows: Cell[][]) {
  const names = new Set(workbook.getSheets().map((sheet) => sheet.getSheetName()));
  let free = name;
  for (let n = 2; names.has(free); n += 1) free = `${name} ${n}`;
  const width = Math.max(...rows.map((row) => row.length));
  const sheet = workbook.create(free, Math.max(100, rows.length + 20), Math.max(20, width + 5));
  sheet.getRange(0, 0, rows.length, width).setValues(rows.map((row) => Array.from({ length: width }, (_, x) => row[x] ?? "")));
  sheet.getRange(0, 0, 1, width).setFontWeight("bold");
  workbook.setActiveSheet(sheet);
  return sheet;
}

export function PivotDialog({ workbook, onClose }: { workbook: Workbook; onClose: () => void }) {
  const [table] = useState(() => selectedTable(workbook)!);
  const names = table.rows[0]!.map((name, index) => String(name || `Column ${columnName(table.area.startColumn + index)}`));
  const firstNumber = table.rows[1]!.findIndex((cell, index) => index > 0 && typeof cell === "number");
  const [row, setRow] = useState(0);
  const [column, setColumn] = useState<number | null>(null);
  const [value, setValue] = useState(firstNumber > 0 ? firstNumber : names.length - 1);
  const [measure, setMeasure] = useState<Measure>(firstNumber > 0 ? "sum" : "count");
  const result = useMemo(() => pivot(table.rows, { row, column, value, measure }), [table, row, column, value, measure]);
  const tooWide = result[0]!.length > MOST_COLUMNS;
  const choices = names.map((name, index) => (
    <option key={index} value={index}>
      {name}
    </option>
  ));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const sheet = newSheet(workbook, "Summary", result);
    sheet.getRange(result.length - 1, 0, 1, result[0]!.length).setFontWeight("bold");
    onClose();
  };
  return (
    <Dialog title="Summarize a table" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-muted">
          The table in {table.name}, with {table.rows.length - 1} rows. Its first row has the names.
        </p>
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="One row for each" value={row} onChange={(e) => setRow(Number(e.target.value))}>
            {choices}
          </SelectField>
          <SelectField label="One column for each" value={column ?? ""} onChange={(e) => setColumn(e.target.value === "" ? null : Number(e.target.value))}>
            <option value="">Nothing</option>
            {choices}
          </SelectField>
          <SelectField label="Calculate the" value={measure} onChange={(e) => setMeasure(e.target.value as Measure)}>
            {MEASURES.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </SelectField>
          <SelectField label="of" value={value} onChange={(e) => setValue(Number(e.target.value))}>
            {choices}
          </SelectField>
        </div>
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="Preview" className="w-full text-[13px]">
            <tbody>
              {[...result.slice(0, PREVIEW), ...(result.length > PREVIEW ? [result.at(-1)!] : [])].map((line, y) => (
                <tr key={y} className="border-b last:border-0">
                  {line.slice(0, 8).map((cell, x) => (
                    <td key={x} className={`px-2 py-1 ${typeof cell === "number" ? "text-right tabular-nums" : ""} ${y === 0 ? "font-medium" : ""}`}>
                      {typeof cell === "number" ? cell.toLocaleString() : cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {tooWide && <p className="text-danger">This would need {result[0]!.length} columns. Choose something with fewer different values.</p>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={tooWide}>
            Put it in a new sheet
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
