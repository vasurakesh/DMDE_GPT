import { useMemo, useState } from "react";

import { Dimension } from "@univerjs/presets";

import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { useToast } from "@/ui/Toast";

import { selectedTable, type Workbook } from "./SheetEditor";
import { clean, CLEANING, type Cleaning } from "./table";

export function CleanDialog({ workbook, onClose }: { workbook: Workbook; onClose: () => void }) {
  const [table] = useState(() => {
    const found = selectedTable(workbook)!;
    const { startRow, startColumn } = found.area;
    const range = workbook.getActiveSheet().getRange(startRow, startColumn, found.rows.length, found.rows[0]!.length);
    return { ...found, formulas: range.getFormulas() };
  });
  const [wanted, setWanted] = useState<ReadonlySet<Cleaning>>(new Set(CLEANING.map(([id]) => id)));
  const found = useMemo(() => clean(table.rows, wanted, (row, column) => !!table.formulas[row]?.[column]), [table, wanted]);
  const all = useMemo(() => clean(table.rows, new Set(CLEANING.map(([id]) => id)), (row, column) => !!table.formulas[row]?.[column]).counts, [table]);
  const toast = useToast();
  const width = table.rows[0]!.length;
  const nothing = !found.cells.length && !found.rows.length;

  const apply = () => {
    const sheet = workbook.getActiveSheet();
    const { startRow, startColumn } = table.area;
    for (const { row, column, value } of found.cells) sheet.getRange(startRow + row, startColumn + column).setValue(value);
    if (found.rows.length) {
      const last = startColumn + width - 1;
      const isWholeWidth = startColumn === 0 && sheet.getLastColumn() <= last;
      // Other tables can stand beside this one, and their rows must not go.
      for (const row of found.rows.toReversed()) {
        if (isWholeWidth) sheet.deleteRow(startRow + row);
        else sheet.getRange(startRow + row, startColumn, 1, width).deleteCells(Dimension.ROWS);
      }
    }
    toast(`${found.cells.length} cells changed and ${found.rows.length} rows removed.`);
    onClose();
  };
  return (
    <Dialog title="Clean the data" onClose={onClose}>
      <div className="space-y-4">
        <p className="text-muted">
          The cells {table.name}. Formulas stay as they are, and you can undo everything.
        </p>
        <ul className="space-y-2">
          {CLEANING.map(([id, label]) => (
            <li key={id}>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={wanted.has(id)}
                  onChange={(e) => setWanted(new Set(e.target.checked ? [...wanted, id] : [...wanted].filter((one) => one !== id)))}
                />
                <span className="flex-1">{label}</span>
                <span className="text-muted text-[13px]">{all[id] ? `${all[id]} found` : "None found"}</span>
              </label>
            </li>
          ))}
        </ul>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={nothing} onClick={apply}>
            Clean
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
