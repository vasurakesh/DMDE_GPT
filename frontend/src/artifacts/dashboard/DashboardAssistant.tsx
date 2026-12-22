import { type ReactNode, useState } from "react";

import { Button } from "@/ui/Button";
import { SelectField } from "@/ui/Field";

import { Assistant } from "../Assistant";
import type { Artifact } from "../queries";
import type { Data, Widget } from "./model";

interface Props {
  artifact: Artifact;
  data: Data[];
  onAdd: (widgets: Widget[]) => void;
  onClose: () => void;
  /** Draws a part as it will look. */
  children: (widget: Widget) => ReactNode;
}

export function DashboardAssistant({ artifact, data, onAdd, onClose, children }: Props) {
  const [table, setTable] = useState(data[0]?.id ?? "");
  return (
    <Assistant
      artifact={artifact}
      label="What do you want to see?"
      placeholder="For example: how the costs of each team develop"
      withSources={false}
      submit="Suggest"
      onAsk={(instruction) => (data.length ? { action: "widgets", instruction, options: { data: table || data[0]!.id } } : "Add some data first.")}
      onClose={onClose}
      result={(result, done) => {
        const widgets = result.widgets as Widget[];
        return (
          <>
            {widgets.map((widget) => (
              <div key={widget.id} className="space-y-2 rounded-lg border p-2.5">
                {children(widget)}
                <Button size="sm" onClick={() => onAdd([widget])}>
                  Add this
                </Button>
              </div>
            ))}
            <Button size="sm" variant="ghost" onClick={done}>
              Close
            </Button>
          </>
        );
      }}
    >
      {() =>
        data.length > 1 && (
          <SelectField label="Data" value={table} onChange={(e) => setTable(e.target.value)}>
            {data.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
              </option>
            ))}
          </SelectField>
        )
      }
    </Assistant>
  );
}
