import { Check, Copy } from "lucide-react";
import { useRef, useState } from "react";

import { Markdown, useCopy } from "@/chat/Markdown";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";

import { type Ask, Assistant } from "../Assistant";
import type { Artifact } from "../queries";
import { cellsOf, selectedTable, type Workbook } from "./SheetEditor";
import { areaName, type Cell } from "./table";

const MOST_ROWS = 5000;

interface Props {
  artifact: Artifact;
  workbook: Workbook;
  onClose: () => void;
}

export function SheetAssistant({ artifact, workbook, onClose }: Props) {
  const [what, setWhat] = useState<"formula" | "analyze">("formula");
  const target = useRef({ sheet: "", row: 0, column: 0, name: "" });
  const { copied, copy } = useCopy();

  const build = (instruction: string): Ask | string => {
    const sheet = workbook.getActiveSheet();
    if (what === "analyze") {
      const table = selectedTable(workbook);
      if (!table || table.rows.length < 2) return "Select a cell in the table first.";
      return { action: "analyze", instruction, options: { rows: filled(table.rows) } };
    }
    const cell = workbook.getActiveCell();
    if (!cell) return "Select the cell for the formula first.";
    const [row, column] = [cell.getRow(), cell.getColumn()];
    // The formula goes beside the table, so everything on the sheet is of interest.
    const area = { startRow: 0, startColumn: 0, endRow: Math.max(0, sheet.getLastRow()), endColumn: Math.max(0, sheet.getLastColumn()) };
    const name = areaName({ startRow: row, endRow: row, startColumn: column, endColumn: column });
    target.current = { sheet: sheet.getSheetId(), row, column, name };
    return { action: "formula", instruction, options: { rows: filled(cellsOf(workbook, sheet.getSheetId(), area)), area: areaName(area), cell: name } };
  };
  return (
    <Assistant
      artifact={artifact}
      label={what === "formula" ? "What should the formula calculate?" : "What do you want to know?"}
      placeholder={what === "formula" ? "For example: the average cost of the rows where the team is North" : "For example: which months cost the most? Leave it empty for the main findings."}
      optional={what === "analyze"}
      withSources={false}
      submit={what === "formula" ? "Write the formula" : "Analyze"}
      onAsk={build}
      onClose={onClose}
      result={(result, done) =>
        "formula" in result ? (
          <>
            <code className="block font-mono text-[13px] wrap-anywhere">{result.formula as string}</code>
            <p className="text-[13px]">{result.explanation as string}</p>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="primary"
                onClick={() => {
                  const { sheet, row, column } = target.current;
                  workbook.getSheetBySheetId(sheet)?.getRange(row, column).setFormula(result.formula as string);
                  done();
                }}
              >
                Insert in {target.current.name}
              </Button>
              <Button size="sm" variant="ghost" onClick={done}>
                Discard
              </Button>
            </div>
          </>
        ) : (
          <>
            <Markdown text={result.markdown as string} />
            <div className="flex gap-2">
              <Button size="sm" onClick={() => void copy(result.markdown as string)}>
                {copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
                {copied ? "Copied" : "Copy"}
              </Button>
              <Button size="sm" variant="ghost" onClick={done}>
                Close
              </Button>
            </div>
          </>
        )
      }
    >
      {(_ask, busy) => (
        <>
          <div role="radiogroup" aria-label="Kind of help" className="flex gap-1.5">
            {(["formula", "analyze"] as const).map((one) => (
              <button
                key={one}
                type="button"
                role="radio"
                aria-checked={what === one}
                disabled={busy}
                className={cn("bg-raised flex-1 rounded-lg border px-2 py-1.5", what === one && "border-accent bg-accent-soft")}
                onClick={() => setWhat(one)}
              >
                {one === "formula" ? "Formula" : "Analysis"}
              </button>
            ))}
          </div>
          <p className="text-muted text-[13px]">
            {what === "formula"
              ? "Select the cell for the formula, and describe what it should calculate."
              : "Select the table, or a cell in it. The figures are calculated exactly, and the model explains them."}
          </p>
        </>
      )}
    </Assistant>
  );
}

/** Without what is empty at the end. JSON has no word for a cell that does not exist. */
const filled = (rows: Cell[][]) => rows.slice(0, MOST_ROWS).map((row) => row.map((cell) => cell ?? null));
