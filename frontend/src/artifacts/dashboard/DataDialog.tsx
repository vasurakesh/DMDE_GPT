import { Plus, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";

import { api, errorText } from "@/api/client";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { InputField, SelectField } from "@/ui/Field";
import { GridEditor } from "@/ui/GridEditor";
import { IconButton } from "@/ui/IconButton";
import { Notice } from "@/ui/State";

import { type Artifact, useArtifacts } from "../queries";
import { type Data, sheetsOf, toData, toRows } from "./model";

/** Above this, typing into single cells makes no sense, and drawing them all takes long. */
const TYPED_ROWS = 300;
const MOST_ROWS = 20_000;

interface Props {
  data: Data[];
  onChange: (data: Data[]) => void;
  onClose: () => void;
}

async function tables(artifact: string) {
  const { content, title } = await api<Artifact>(`artifacts/${artifact}`);
  return { title, sheets: sheetsOf((content as { workbook: object }).workbook) };
}

export function DataDialog({ data, onChange, onClose }: Props) {
  const [open, setOpen] = useState<string | null>(data[0]?.id ?? null);
  const [draft, setDraft] = useState<{ name: string; rows: string[][] } | null>(() => (data[0] ? { name: data[0].name, rows: toRows(data[0]) } : null));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const sheets = useArtifacts({ kinds: ["sheet"] });
  const table = data.find((one) => one.id === open);
  const isLarge = (table?.rows.length ?? 0) > TYPED_ROWS;

  const show = (next: Data | null) => {
    setOpen(next?.id ?? null);
    setDraft(next && { name: next.name, rows: toRows(next) });
  };
  /** What was typed, taken into the list. */
  const kept = () => {
    if (!draft || !table) return data;
    const same = draft.name === table.name && JSON.stringify(draft.rows) === JSON.stringify(toRows(table));
    return same ? data : data.map((one) => (one === table ? toData(draft.name.trim() || "Data", isLarge ? [table.columns.map((c) => c.name), ...table.rows] : draft.rows, table) : one));
  };
  const add = (made: Data[]) => {
    onChange([...kept(), ...made]);
    if (made[0]) show(made[0]);
  };
  const load = async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (problem) {
      setError(errorText(problem));
    } finally {
      setBusy(false);
    }
  };
  const take = (artifact: string) =>
    load(async () => {
      const { title, sheets: found } = await tables(artifact);
      const made = found.filter((sheet) => sheet.rows.length > 1).map((sheet) => ({ ...toData(found.length > 1 ? `${title}: ${sheet.name}` : title, sheet.rows.slice(0, MOST_ROWS + 1)), from: { artifact, sheet: sheet.id } }));
      if (!made.length) throw new Error("There is no table in this spreadsheet.");
      add(made);
    });
  const refresh = (old: Data) =>
    load(async () => {
      const { sheets: found } = await tables(old.from!.artifact);
      const sheet = found.find((one) => one.id === old.from!.sheet);
      if (!sheet) throw new Error("This sheet is no longer in the spreadsheet.");
      const next = toData(old.name, sheet.rows.slice(0, MOST_ROWS + 1), old);
      onChange(data.map((one) => (one === old ? next : one)));
      show(next);
    });
  return (
    <Dialog title="Data" onClose={onClose}>
      <div className="space-y-4">
        {data.length > 0 && (
          <div role="tablist" aria-label="Tables" className="flex flex-wrap gap-1.5">
            {data.map((one) => (
              <Button
                key={one.id}
                size="sm"
                role="tab"
                aria-selected={one.id === open}
                variant={one.id === open ? "secondary" : "ghost"}
                onClick={() => {
                  onChange(kept());
                  show(one);
                }}
              >
                {one.name}
              </Button>
            ))}
          </div>
        )}
        {table && draft && (
          <div className="space-y-3">
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <InputField label="Name" maxLength={80} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
              </div>
              {table.from && (
                <IconButton label="Take the newest figures from the spreadsheet" busy={busy} onClick={() => void refresh(table)}>
                  <RefreshCw className="size-4" />
                </IconButton>
              )}
              <IconButton
                label="Remove this table and what shows it"
                onClick={() => {
                  const left = data.filter((one) => one !== table);
                  onChange(left);
                  show(left[0] ?? null);
                }}
              >
                <Trash2 className="size-4" />
              </IconButton>
            </div>
            {isLarge ? (
              <p className="text-muted">
                {table.rows.length} rows with the columns {table.columns.map((one) => one.name).join(", ")}. Change them in the spreadsheet, and take the newest figures here.
              </p>
            ) : (
              <>
                <GridEditor label={draft.name} rows={draft.rows} maxRows={TYPED_ROWS + 1} maxColumns={20} onChange={(rows) => setDraft({ ...draft, rows })} />
                <p className="text-muted text-[13px]">The first row has the names of the columns. You can paste cells from a spreadsheet.</p>
              </>
            )}
          </div>
        )}
        {error && <Notice tone="danger">{error}</Notice>}
        <div className="grid items-end gap-3 border-t pt-4 sm:grid-cols-2">
          <SelectField label="Take figures from a spreadsheet" value="" disabled={busy} onChange={(e) => e.target.value && void take(e.target.value)}>
            <option value="">{busy ? "Reading…" : "Choose one"}</option>
            {(sheets.data?.results ?? []).map((sheet) => (
              <option key={sheet.id} value={sheet.id}>
                {sheet.title}
              </option>
            ))}
          </SelectField>
          <Button onClick={() => add([toData("New table", [["Name", "Value"], ["A", 1], ["B", 2]])])}>
            <Plus className="size-4" aria-hidden />
            Type a table
          </Button>
        </div>
        <div className="flex justify-end">
          <Button
            variant="primary"
            onClick={() => {
              onChange(kept());
              onClose();
            }}
          >
            Done
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
