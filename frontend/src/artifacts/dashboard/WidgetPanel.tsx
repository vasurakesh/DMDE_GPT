import { CHART_TYPES, type ChartType } from "@/charts/ChartView";
import { Field, inputClass, InputField, SelectField } from "@/ui/Field";
import { SidePanel } from "@/ui/SidePanel";

import { type Measure, MEASURES } from "../sheet/table";
import type { Data, Widget } from "./model";

interface Props {
  widget: Widget;
  data: Data[];
  onChange: (values: Partial<Widget>, merge?: string) => void;
  onClose: () => void;
}

const NAMES = { stat: "Figure", chart: "Chart", table: "Table", text: "Text" };

export function WidgetPanel({ widget, data, onChange, onClose }: Props) {
  const table = data.find((one) => one.id === widget.data);
  const columns = table?.columns ?? [];
  const isNumber = columns.find((one) => one.name === widget.value)?.type === "number";
  const chooseTable = (id: string) => {
    const next = data.find((one) => one.id === id)!;
    const numbers = next.columns.find((one) => one.type === "number");
    onChange({
      data: id,
      ...(widget.type === "table"
        ? { columns: next.columns.map((one) => one.name) }
        : { value: (numbers ?? next.columns[0]!).name, measure: numbers ? "sum" : "count" }),
      ...(widget.type === "chart" && { group: next.columns[0]!.name }),
    });
  };
  const chooseValue = (value: string) => {
    const canAdd = columns.find((one) => one.name === value)?.type === "number";
    onChange({ value, ...(!canAdd && { measure: "count" }) });
  };
  const names = columns.map((one) => <option key={one.name}>{one.name}</option>);
  return (
    <SidePanel title={NAMES[widget.type]} onClose={onClose}>
      <div className="space-y-4">
        {widget.type === "text" ? (
          <Field label="Text" hint="You can use Markdown, such as **bold** and # for a heading.">
            {(props) => (
              <textarea {...props} autoFocus rows={8} maxLength={10_000} className={inputClass} value={widget.text ?? ""} onChange={(e) => onChange({ text: e.target.value }, "text")} />
            )}
          </Field>
        ) : (
          <InputField label="Title" maxLength={120} value={widget.title} onChange={(e) => onChange({ title: e.target.value }, "title")} />
        )}
        {widget.type !== "text" && data.length > 1 && (
          <SelectField label="Data" value={widget.data} onChange={(e) => chooseTable(e.target.value)}>
            {data.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
              </option>
            ))}
          </SelectField>
        )}
        {widget.type === "chart" && (
          <>
            <SelectField label="Type" value={widget.chart} onChange={(e) => onChange({ chart: e.target.value as ChartType })}>
              {CHART_TYPES.filter(([id]) => id !== "stacked").map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </SelectField>
            <SelectField label="One part for each" value={widget.group} onChange={(e) => onChange({ group: e.target.value })}>
              {names}
            </SelectField>
          </>
        )}
        {(widget.type === "chart" || widget.type === "stat") && (
          <>
            <SelectField label="Show the" value={widget.measure} onChange={(e) => onChange({ measure: e.target.value as Measure })}>
              {MEASURES.map(([id, label]) => (
                <option key={id} value={id} disabled={!isNumber && id !== "count"}>
                  {label}
                </option>
              ))}
            </SelectField>
            <SelectField label="of" value={widget.value} onChange={(e) => chooseValue(e.target.value)}>
              {names}
            </SelectField>
          </>
        )}
        {widget.type === "table" && (
          <fieldset>
            <legend className="mb-1.5 font-medium">Columns</legend>
            {columns.map(({ name }) => {
              const all = widget.columns ?? columns.map((one) => one.name);
              return (
                <label key={name} className="flex items-center gap-2 py-0.5">
                  <input
                    type="checkbox"
                    checked={all.includes(name)}
                    onChange={(e) => onChange({ columns: e.target.checked ? [...all, name] : all.filter((one) => one !== name) })}
                  />
                  {name}
                </label>
              );
            })}
          </fieldset>
        )}
        <SelectField label="Width" value={widget.size} onChange={(e) => onChange({ size: e.target.value as Widget["size"] })}>
          <option value="small">A quarter</option>
          <option value="medium">Half</option>
          <option value="wide">Whole</option>
        </SelectField>
      </div>
    </SidePanel>
  );
}
