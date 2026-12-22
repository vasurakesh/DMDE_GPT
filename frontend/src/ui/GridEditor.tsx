import { Minus, Plus } from "lucide-react";
import { type ClipboardEvent, type KeyboardEvent, useRef } from "react";

import { Button } from "./Button";

interface Props {
  rows: string[][];
  label: string;
  /** The first row and column have names in them. */
  hasNames?: boolean;
  maxRows?: number;
  maxColumns?: number;
  onChange: (rows: string[][]) => void;
}

const resize = (rows: string[][], height: number, width: number) =>
  Array.from({ length: height }, (_, y) => Array.from({ length: width }, (_, x) => rows[y]?.[x] ?? ""));

/** Cells to type in. A part of a spreadsheet can be pasted into them. */
export function GridEditor({ rows, label, hasNames = false, maxRows = 60, maxColumns = 12, onChange }: Props) {
  const table = useRef<HTMLTableElement>(null);
  const height = rows.length;
  const width = Math.max(1, ...rows.map((row) => row.length));
  const set = (y: number, x: number, value: string) => onChange(resize(rows, height, width).map((row, r) => (r === y ? row.with(x, value) : row)));
  const paste = (event: ClipboardEvent, y: number, x: number) => {
    const text = event.clipboardData.getData("text/plain").replace(/\r?\n$/, "");
    if (!/[\t\n]/.test(text)) return;
    event.preventDefault();
    const cells = text.split(/\r?\n/).map((line) => line.split("\t"));
    const next = resize(rows, Math.min(maxRows, Math.max(height, y + cells.length)), Math.min(maxColumns, Math.max(width, x + Math.max(...cells.map((c) => c.length)))));
    cells.forEach((line, dy) =>
      line.forEach((value, dx) => {
        if (next[y + dy]?.[x + dx] !== undefined) next[y + dy]![x + dx] = value.trim();
      }),
    );
    onChange(next);
  };
  const walk = (event: KeyboardEvent, y: number, x: number) => {
    const step = { ArrowDown: 1, Enter: 1, ArrowUp: -1 }[event.key];
    if (!step || event.nativeEvent.isComposing) return;
    event.preventDefault();
    table.current?.querySelector<HTMLInputElement>(`[data-cell="${y + step}-${x}"]`)?.focus();
  };
  return (
    <div>
      <div className="max-h-80 overflow-auto rounded-lg border">
        <table ref={table} aria-label={label} className="border-collapse">
          <tbody>
            {resize(rows, height, width).map((row, y) => (
              <tr key={y}>
                {row.map((cell, x) => (
                  <td key={x} className={hasNames && (y === 0 || x === 0) ? "bg-panel border font-medium" : "border"}>
                    <input
                      aria-label={`Row ${y + 1}, column ${x + 1}`}
                      data-cell={`${y}-${x}`}
                      className="focus:outline-accent w-28 bg-transparent px-2 py-1.5"
                      value={cell}
                      onChange={(e) => set(y, x, e.target.value)}
                      onPaste={(e) => paste(e, y, x)}
                      onKeyDown={(e) => walk(e, y, x)}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex flex-wrap gap-1">
        <Button size="sm" variant="ghost" disabled={height >= maxRows} onClick={() => onChange(resize(rows, height + 1, width))}>
          <Plus className="size-3.5" aria-hidden /> Row
        </Button>
        <Button size="sm" variant="ghost" disabled={height <= 1} onClick={() => onChange(resize(rows, height - 1, width))}>
          <Minus className="size-3.5" aria-hidden /> Row
        </Button>
        <Button size="sm" variant="ghost" disabled={width >= maxColumns} onClick={() => onChange(resize(rows, height, width + 1))}>
          <Plus className="size-3.5" aria-hidden /> Column
        </Button>
        <Button size="sm" variant="ghost" disabled={width <= 1} onClick={() => onChange(resize(rows, height, width - 1))}>
          <Minus className="size-3.5" aria-hidden /> Column
        </Button>
      </div>
    </div>
  );
}

/** What somebody typed as a number: "1,234.5" and "12 %" too. Null when it is none. */
export function toNumber(text: string): number | null {
  const plain = text.replace(/[\s\u00a0%€$£₹]/g, "").replace(/,(?=\d{3}(\D|$))/g, "");
  if (!plain) return null;
  const value = Number(plain.replace(/,(\d{1,2})$/, ".$1"));
  return Number.isFinite(value) ? value : null;
}
