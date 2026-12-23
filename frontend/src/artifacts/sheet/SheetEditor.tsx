import { BrushCleaning, ChartColumn, Sigma, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { useToast } from "@/ui/Toast";
import { Toolbar } from "@/ui/ToolButton";
import { useDark } from "@/ui/useDark";

import type { EditorProps } from "../editor";
import { ChartsPanel } from "./ChartsPanel";
import { CleanDialog } from "./CleanDialog";
import { PivotDialog } from "./PivotDialog";
import { SheetAssistant } from "./SheetAssistant";
import { areaName, type Cell, type SheetChart } from "./table";
import { type FUniver, type IWorkbookData, openWorkbook } from "./univer";

export interface SheetContent {
  workbook: IWorkbookData;
  charts?: SheetChart[];
}

export type Workbook = NonNullable<ReturnType<FUniver["getActiveWorkbook"]>>;

type Panel = "charts" | "ai" | null;

export default function SheetEditor({ content, artifact, canEdit, onChange }: EditorProps<SheetContent>) {
  const box = useRef<HTMLDivElement>(null);
  const [api, setApi] = useState<FUniver | null>(null);
  const [charts, setCharts] = useState(content.charts ?? []);
  const [panel, setPanel] = useState<Panel>(charts.length ? "charts" : null);
  const [dialog, setDialog] = useState<"pivot" | "clean" | null>(null);
  // Counts what changed in the cells, so that charts can follow.
  const [round, setRound] = useState(0);
  const chartsNow = useRef(charts);
  const tell = useRef(onChange);
  tell.current = onChange;
  const first = useRef(content.workbook);
  const dark = useDark();
  const toast = useToast();
  const canUse = useCan()("artifacts.use");

  const save = useRef((_api: FUniver) => undefined as void);
  save.current = (from) =>
    tell.current(() => {
      const workbook = from.getActiveWorkbook();
      if (workbook) first.current = workbook.save();
      return { workbook: first.current, charts: chartsNow.current };
    });

  useEffect(() => {
    // It draws with React of its own, so each start gets an element that nobody used before.
    const container = document.createElement("div");
    container.style.height = "100%";
    box.current!.append(container);
    const { univer, api: opened } = openWorkbook(container, first.current, { canEdit, dark: document.documentElement.classList.contains("dark") });
    let touched = false;
    let timer: ReturnType<typeof setTimeout>;
    const listener = opened.addEvent(opened.Event.CommandExecuted, ({ id }) => {
      // The box in which a cell is typed is a small document. The cell changes when the typing is done.
      if (!id.includes(".mutation.") || id.startsWith("doc.")) return;
      // Formulas are calculated on opening too, and that alone is no change.
      if (!touched && id.startsWith("formula.")) return;
      touched = true;
      clearTimeout(timer);
      timer = setTimeout(() => setRound((old) => old + 1), 300);
      if (canEdit) save.current(opened);
    });
    setApi(opened);
    return () => {
      clearTimeout(timer);
      listener.dispose();
      first.current = opened.getActiveWorkbook()?.save() ?? first.current;
      setApi(null);
      // React does not allow one tree to be taken down while it draws another.
      setTimeout(() => {
        univer.dispose();
        container.remove();
      });
    };
  }, [canEdit]);
  useEffect(() => {
    if (api && api.isDarkMode() !== dark) api.toggleDarkMode(dark);
  }, [api, dark]);

  const workbook = api?.getActiveWorkbook() ?? null;
  const changeCharts = (next: SheetChart[]) => {
    chartsNow.current = next;
    setCharts(next);
    if (api) save.current(api);
  };
  const addChart = () => {
    const found = workbook && selectedTable(workbook);
    if (!found || found.rows.length < 2 || found.rows[0]!.length < 2) {
      toast("Select a table with names in its first row and first column.", true);
      return;
    }
    changeCharts([...charts, { sheet: found.sheet, type: "bar", title: "", range: found.area }]);
    setPanel("charts");
  };
  const open = (which: "pivot" | "clean") => {
    const found = workbook && selectedTable(workbook);
    if (found && found.rows.length > 1) setDialog(which);
    else toast("Select a cell in a table first.", true);
  };
  const toggle = (which: Panel) => setPanel(panel === which ? null : which);
  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <Toolbar label="Work with the data">
          {canEdit && (
            <>
              <Button size="sm" variant="ghost" onClick={addChart}>
                <ChartColumn className="size-4" aria-hidden />
                Chart from the selection
              </Button>
              <Button size="sm" variant="ghost" onClick={() => open("pivot")}>
                <Sigma className="size-4" aria-hidden />
                Summarize a table
              </Button>
              <Button size="sm" variant="ghost" onClick={() => open("clean")}>
                <BrushCleaning className="size-4" aria-hidden />
                Clean the data
              </Button>
            </>
          )}
          <span className="ml-auto" />
          {charts.length > 0 && (
            <Button size="sm" variant={panel === "charts" ? "secondary" : "ghost"} aria-pressed={panel === "charts"} onClick={() => toggle("charts")}>
              Charts ({charts.length})
            </Button>
          )}
          {canEdit && canUse && (
            <Button size="sm" variant={panel === "ai" ? "secondary" : "ghost"} aria-pressed={panel === "ai"} onClick={() => toggle("ai")}>
              <Sparkles className="text-accent size-4" aria-hidden />
              AI help
            </Button>
          )}
        </Toolbar>
        <div ref={box} className="min-h-0 flex-1" />
      </div>
      {workbook && panel === "charts" && (
        <ChartsPanel workbook={workbook} round={round} charts={charts} canEdit={canEdit} onChange={changeCharts} onClose={() => setPanel(null)} />
      )}
      {workbook && panel === "ai" && canEdit && <SheetAssistant artifact={artifact} workbook={workbook} onClose={() => setPanel(null)} />}
      {workbook && dialog === "pivot" && <PivotDialog workbook={workbook} onClose={() => setDialog(null)} />}
      {workbook && dialog === "clean" && <CleanDialog workbook={workbook} onClose={() => setDialog(null)} />}
    </div>
  );
}

export interface Table {
  sheet: string;
  name: string;
  area: { startRow: number; endRow: number; startColumn: number; endColumn: number };
  rows: Cell[][];
}

/** The selected cells, or the whole table around the one cell that is selected. */
export function selectedTable(workbook: Workbook): Table | null {
  const sheet = workbook.getActiveSheet();
  let range = workbook.getActiveRange();
  if (!range) return null;
  if (range.getHeight() * range.getWidth() === 1) range = range.getDataRegion();
  // A whole column or sheet can be selected. Below the data there is nothing to read.
  const { startRow, startColumn, endRow, endColumn } = range.getRange();
  const area = {
    startRow,
    startColumn,
    endRow: Math.max(startRow, Math.min(endRow, sheet.getLastRow())),
    endColumn: Math.max(startColumn, Math.min(endColumn, sheet.getLastColumn())),
  };
  return { sheet: sheet.getSheetId(), name: areaName(area), area, rows: cellsOf(workbook, sheet.getSheetId(), area) };
}

export function cellsOf(workbook: Workbook, sheet: string, { startRow, endRow, startColumn, endColumn }: Table["area"]): Cell[][] {
  const range = workbook.getSheetBySheetId(sheet)?.getRange(startRow, startColumn, endRow - startRow + 1, endColumn - startColumn + 1);
  return (range?.getRawValues() ?? []) as Cell[][];
}
