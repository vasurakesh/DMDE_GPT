import { useState } from "react";

import { type ChartData, isRound } from "@/charts/ChartView";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { GridEditor, toNumber } from "@/ui/GridEditor";

import type { SlideElement } from "./model";

interface Props {
  element: SlideElement;
  onSave: (values: Partial<SlideElement>) => void;
  onClose: () => void;
}

/** The figures of a chart, or the cells of a table. */
export function DataDialog({ element, onSave, onClose }: Props) {
  const { chart } = element;
  const [rows, setRows] = useState(() => (chart ? toRows(chart) : (element.rows ?? [[""]])));
  const save = () => {
    onSave(chart ? { chart: fromRows(chart, rows) } : { rows });
    onClose();
  };
  return (
    <Dialog title={chart ? "Data of the chart" : "Table"} onClose={onClose}>
      {chart && (
        <p className="text-muted mb-3">
          The first column has the names, and the first row the name of each series.
          {isRound(chart.type) && " A pie or a ring shows only the first series."}
        </p>
      )}
      <GridEditor label="Cells" rows={rows} hasNames={!!chart} maxRows={chart ? 25 : 15} maxColumns={chart ? 9 : 10} onChange={setRows} />
      <p className="text-muted mt-1 text-[13px]">You can paste cells from a spreadsheet.</p>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" onClick={save}>
          Apply
        </Button>
      </div>
    </Dialog>
  );
}

const toRows = ({ categories, series }: ChartData) => [
  ["", ...series.map((one) => one.name)],
  ...categories.map((name, index) => [name, ...series.map((one) => String(one.values[index] ?? ""))]),
];

function fromRows(chart: ChartData, rows: string[][]): ChartData {
  const lines = rows.slice(1).filter((row) => row.some((cell) => cell.trim()));
  const width = Math.max(...rows.map((row) => row.length));
  const series = Array.from({ length: width - 1 }, (_, index) => ({
    name: rows[0]?.[index + 1]?.trim() ?? "",
    values: lines.map((row) => toNumber(row[index + 1] ?? "")),
  }));
  return { ...chart, categories: lines.map((row) => row[0] ?? ""), series: series.filter((one) => one.name || one.values.some((v) => v !== null)) };
}
