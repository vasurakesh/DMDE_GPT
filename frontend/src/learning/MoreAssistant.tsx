import { type ReactNode, useState } from "react";

import { Assistant } from "@/artifacts/Assistant";
import { LEVELS } from "@/artifacts/kinds";
import type { Artifact } from "@/artifacts/queries";
import { Button } from "@/ui/Button";
import { SelectField } from "@/ui/Field";

interface Props<Row> {
  artifact: Artifact;
  field: "cards" | "questions";
  onAdd: (rows: Row[]) => void;
  onClose: () => void;
  show: (row: Row) => ReactNode;
}

/** Asks for more cards or questions. Each one can be left out before the rest is added. */
export function MoreAssistant<Row extends { id: string }>({ artifact, field, onAdd, onClose, show }: Props<Row>) {
  const [count, setCount] = useState(5);
  const [difficulty, setDifficulty] = useState("");
  const [without, setWithout] = useState<ReadonlySet<string>>(new Set());
  return (
    <Assistant
      artifact={artifact}
      label="What should they be about?"
      placeholder="Leave it empty for more of the same, or name a topic"
      optional
      submit="Write some"
      onAsk={(instruction) => {
        setWithout(new Set());
        return { action: "more", instruction, options: { count, ...(field === "questions" && { difficulty }) } };
      }}
      onClose={onClose}
      result={(result, done) => {
        const rows = result[field] as Row[];
        const wanted = rows.filter((row) => !without.has(row.id));
        return (
          <>
            <ul className="space-y-2">
              {rows.map((row) => (
                <li key={row.id}>
                  <label className="flex items-start gap-2 text-[13px]">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={!without.has(row.id)}
                      onChange={(e) => setWithout(new Set(e.target.checked ? [...without].filter((id) => id !== row.id) : [...without, row.id]))}
                    />
                    <span className="min-w-0 flex-1">{show(row)}</span>
                  </label>
                </li>
              ))}
            </ul>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="primary"
                disabled={!wanted.length}
                onClick={() => {
                  onAdd(wanted);
                  done();
                }}
              >
                Add {wanted.length}
              </Button>
              <Button size="sm" variant="ghost" onClick={done}>
                Discard
              </Button>
            </div>
          </>
        );
      }}
    >
      {(_ask, busy) => (
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="How many" disabled={busy} value={count} onChange={(e) => setCount(Number(e.target.value))}>
            {[3, 5, 10, 15].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </SelectField>
          {field === "questions" && (
            <SelectField label="Difficulty" disabled={busy} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
              {LEVELS.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </SelectField>
          )}
        </div>
      )}
    </Assistant>
  );
}
