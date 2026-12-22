import { Trash2 } from "lucide-react";
import { useMemo } from "react";

import { APP_LOOK, CHART_TYPES, type ChartType, ChartView } from "@/charts/ChartView";
import { IconButton } from "@/ui/IconButton";
import { SidePanel } from "@/ui/SidePanel";
import { useDark } from "@/ui/useDark";

import { cellsOf, type Workbook } from "./SheetEditor";
import { areaName, chartData, type SheetChart } from "./table";

interface Props {
  workbook: Workbook;
  round: number;
  charts: SheetChart[];
  canEdit: boolean;
  onChange: (charts: SheetChart[]) => void;
  onClose: () => void;
}

/** The charts of the workbook. They follow the cells, and Excel gets them beside the table. */
export function ChartsPanel({ workbook, round, charts, canEdit, onChange, onClose }: Props) {
  const look = APP_LOOK[useDark() ? "dark" : "light"];
  const data = useMemo(
    () => (void round, charts.map((chart) => chartData(cellsOf(workbook, chart.sheet, chart.range), chart))),
    [workbook, round, charts],
  );
  const set = (index: number, values: Partial<SheetChart>) => onChange(charts.map((one, n) => (n === index ? { ...one, ...values } : one)));
  return (
    <SidePanel title="Charts" onClose={onClose}>
      {!charts.length && <p className="text-muted">Select a table and choose “Chart from the selection”.</p>}
      <ul className="space-y-3">
        {charts.map((chart, index) => {
          const sheet = workbook.getSheetBySheetId(chart.sheet);
          return (
            <li key={index} className="bg-raised rounded-lg border p-3">
              {canEdit && (
                <div className="mb-2 flex items-center gap-1.5">
                  <input
                    aria-label="Title of the chart"
                    placeholder="Title"
                    maxLength={200}
                    className="hover:bg-hover min-w-0 flex-1 rounded bg-transparent px-1 py-1 font-medium"
                    value={chart.title}
                    onChange={(e) => set(index, { title: e.target.value })}
                  />
                  <select
                    aria-label="Type of chart"
                    className="bg-raised h-7 w-24 rounded border px-1 text-[13px]"
                    value={chart.type}
                    onChange={(e) => set(index, { type: e.target.value as ChartType })}
                  >
                    {CHART_TYPES.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                  <IconButton label="Delete the chart" onClick={() => onChange(charts.filter((_, n) => n !== index))}>
                    <Trash2 className="size-4" />
                  </IconButton>
                </div>
              )}
              <div className="h-56">
                {sheet ? (
                  <ChartView data={canEdit ? { ...data[index]!, title: "" } : data[index]!} look={{ ...look, size: 11 }} />
                ) : (
                  <p className="text-muted">The sheet of this chart was deleted.</p>
                )}
              </div>
              {sheet && (
                <button type="button" className="text-muted hover:text-ink mt-1 text-xs" onClick={() => workbook.setActiveSheet(sheet)}>
                  {sheet.getSheetName()}, {areaName(chart.range)}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </SidePanel>
  );
}
