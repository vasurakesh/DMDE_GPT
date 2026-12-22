import { ArrowLeft, ArrowRight, ChartColumn, Database, Filter as FilterIcon, Hash, Pencil, Plus, Redo2, Sparkles, Table as TableIcon, Trash2, Type, Undo2, X } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useCan } from "@/auth/session";
import { APP_LOOK, ChartView } from "@/charts/ChartView";
import { Markdown } from "@/chat/Markdown";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Menu, MenuItem } from "@/ui/Menu";
import { Toolbar, ToolButton, ToolGap } from "@/ui/ToolButton";
import { useDark } from "@/ui/useDark";
import { useHistory, useUndoKeys } from "@/ui/useHistory";

import type { EditorProps } from "../editor";
import { DashboardAssistant } from "./DashboardAssistant";
import { DataDialog } from "./DataDialog";
import { chartOf, type Chosen, type DashboardContent, type Data, type Filter, filtered, filterKey, measureName, nameOf, newId, statOf, type Value, valuesOf, type Widget } from "./model";
import { WidgetPanel } from "./WidgetPanel";

const icon = "size-4";
const SIZES = { small: "col-span-12 sm:col-span-6 xl:col-span-3", medium: "col-span-12 xl:col-span-6", wide: "col-span-12" };
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const ADD = [
  ["stat", "Figure", Hash],
  ["chart", "Chart", ChartColumn],
  ["table", "Table", TableIcon],
  ["text", "Text", Type],
] as const;

export default function DashboardEditor({ artifact, content, canEdit, onChange }: EditorProps<DashboardContent>) {
  const history = useHistory<DashboardContent>({ ...content, filters: content.filters ?? [] }, (now) => onChange(() => now));
  const { data, widgets, filters } = history.now;
  const [chosen, setChosen] = useState<Chosen>({});
  const [panel, setPanel] = useState<{ widget: string } | "ai" | null>(null);
  const [showData, setShowData] = useState(false);
  const canUse = useCan()("artifacts.use");
  useUndoKeys(history, canEdit);

  const set = (values: Partial<DashboardContent>, merge?: string) => history.set((old) => ({ ...old, ...values }), merge);
  const setWidget = (id: string, values: Partial<Widget>, merge?: string) =>
    history.set((old) => ({ ...old, widgets: old.widgets.map((one) => (one.id === id ? { ...one, ...values } : one)) }), merge && `${merge}-${id}`);
  const add = (type: Widget["type"]) => {
    const [table] = data;
    if (!table && type !== "text") return setShowData(true);
    const numbers = table?.columns.find((one) => one.type === "number");
    const made: Widget = { id: newId(), type, title: "", size: type === "stat" ? "small" : type === "chart" ? "medium" : "wide" };
    if (type === "text") made.text = "";
    else Object.assign(made, { data: table!.id }, type === "table" ? { columns: table!.columns.map((one) => one.name) } : { value: (numbers ?? table!.columns[0]!).name, measure: numbers ? "sum" : "count" });
    if (type === "chart") Object.assign(made, { chart: "bar", group: (table!.columns.find((one) => one.type === "text") ?? table!.columns[0]!).name });
    set({ widgets: [...widgets, made] });
    setPanel({ widget: made.id });
  };
  const choose = (filter: Filter, value: string | undefined) =>
    setChosen(({ [filterKey(filter)]: _old, ...rest }) => (value === undefined ? rest : { ...rest, [filterKey(filter)]: value }));
  const open = typeof panel === "object" && panel ? widgets.find((one) => one.id === panel.widget) : undefined;
  // Choosing a part of a chart filters by it, even without a filter for that column.
  const extra = Object.keys(chosen)
    .filter((key) => !filters.some((one) => filterKey(one) === key))
    .map((key) => ({ data: key.slice(0, key.indexOf("/")), column: key.slice(key.indexOf("/") + 1) }));
  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        {canEdit && (
          <Toolbar label="Dashboard">
            <ToolButton label="Undo" disabled={!history.canUndo} onClick={history.undo}>
              <Undo2 className={icon} />
            </ToolButton>
            <ToolButton label="Redo" disabled={!history.canRedo} onClick={history.redo}>
              <Redo2 className={icon} />
            </ToolButton>
            <ToolGap />
            <Menu
              align="start"
              trigger={
                <Button size="sm" variant="ghost">
                  <Plus className={icon} aria-hidden />
                  Add
                </Button>
              }
            >
              {ADD.map(([type, label, Icon]) => (
                <MenuItem key={type} icon={<Icon className={icon} />} onSelect={() => add(type)}>
                  {label}
                </MenuItem>
              ))}
            </Menu>
            <Button size="sm" variant="ghost" onClick={() => setShowData(true)}>
              <Database className={icon} aria-hidden />
              Data
            </Button>
            {data.length > 0 && <FilterMenu data={data} filters={filters} onChange={(next) => set({ filters: next })} />}
            <span className="ml-auto" />
            {canUse && (
              <Button size="sm" variant={panel === "ai" ? "secondary" : "ghost"} aria-pressed={panel === "ai"} onClick={() => setPanel(panel === "ai" ? null : "ai")}>
                <Sparkles className="text-accent size-4" aria-hidden />
                AI help
              </Button>
            )}
          </Toolbar>
        )}
        {filters.length + extra.length > 0 && (
          <div role="group" aria-label="Filters" className="flex flex-wrap items-center gap-2 border-b px-4 py-2">
            {filters.map((filter) => {
              const table = data.find((one) => one.id === filter.data);
              if (!table) return null;
              return (
                <label key={filterKey(filter)} className="flex items-center gap-1.5 text-[13px]">
                  {filter.column}
                  <select
                    className="bg-raised h-8 max-w-48 rounded-lg border px-2"
                    value={chosen[filterKey(filter)] ?? ""}
                    onChange={(e) => choose(filter, e.target.value || undefined)}
                  >
                    <option value="">All</option>
                    {valuesOf(table, filter.column).map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                  </select>
                </label>
              );
            })}
            {extra.map((filter) => (
              <Button key={filterKey(filter)} size="sm" onClick={() => choose(filter, undefined)}>
                {filter.column}: {chosen[filterKey(filter)]}
                <X className="size-3.5" aria-label="Remove this filter" />
              </Button>
            ))}
          </div>
        )}
        <div className="bg-panel min-h-0 flex-1 overflow-y-auto p-4">
          {!widgets.length && (
            <div className="flex h-full flex-col items-center justify-center gap-3 text-center">
              <p className="font-medium">There is nothing on this dashboard yet</p>
              {canEdit && <Button onClick={() => (data.length ? add("chart") : setShowData(true))}>{data.length ? "Add a chart" : "Add some data"}</Button>}
            </div>
          )}
          <ul className="grid grid-cols-12 gap-4">
            {widgets.map((widget, index) => {
              const shift = (step: number) => set({ widgets: widgets.toSpliced(index, 1).toSpliced(index + step, 0, widget) });
              return (
                <li key={widget.id} className={cn("group bg-raised relative min-w-0 rounded-xl border p-4", SIZES[widget.size], open?.id === widget.id && "outline-accent outline-2")}>
                  <Shown widget={widget} data={data.find((one) => one.id === widget.data)} chosen={chosen} onChoose={choose} />
                  {canEdit && (
                    <div className="bg-raised absolute top-2 right-2 flex rounded-lg border opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
                      <ToolButton label="Move back" disabled={index === 0} onClick={() => shift(-1)}>
                        <ArrowLeft className={icon} />
                      </ToolButton>
                      <ToolButton label="Move forward" disabled={index === widgets.length - 1} onClick={() => shift(1)}>
                        <ArrowRight className={icon} />
                      </ToolButton>
                      <ToolButton label={`Change ${widget.title || "this part"}`} onClick={() => setPanel({ widget: widget.id })}>
                        <Pencil className={icon} />
                      </ToolButton>
                      <ToolButton label={`Remove ${widget.title || "this part"}`} onClick={() => set({ widgets: widgets.toSpliced(index, 1) })}>
                        <Trash2 className={icon} />
                      </ToolButton>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </div>
      {open && canEdit && <WidgetPanel key={open.id} widget={open} data={data} onChange={(values, merge) => setWidget(open.id, values, merge)} onClose={() => setPanel(null)} />}
      {panel === "ai" && canEdit && (
        <DashboardAssistant artifact={artifact} data={data} onAdd={(made) => set({ widgets: [...widgets, ...made] })} onClose={() => setPanel(null)}>
          {(widget) => <Shown widget={widget} data={data.find((one) => one.id === widget.data)} chosen={{}} />}
        </DashboardAssistant>
      )}
      {showData && (
        <DataDialog
          data={data}
          onChange={(next) => {
            const known = new Set(next.map((one) => one.id));
            set({ data: next, widgets: widgets.filter((one) => !one.data || known.has(one.data)), filters: filters.filter((one) => known.has(one.data)) });
          }}
          onClose={() => setShowData(false)}
        />
      )}
    </div>
  );
}

function FilterMenu({ data, filters, onChange }: { data: Data[]; filters: Filter[]; onChange: (filters: Filter[]) => void }) {
  return (
    <Menu
      align="start"
      trigger={
        <Button size="sm" variant="ghost">
          <FilterIcon className={icon} aria-hidden />
          Filters
        </Button>
      }
    >
      {data.flatMap((table) =>
        table.columns.map(({ name }) => {
          const filter = { data: table.id, column: name };
          const isOn = filters.some((one) => filterKey(one) === filterKey(filter));
          return (
            <MenuItem key={filterKey(filter)} onSelect={() => onChange(isOn ? filters.filter((one) => filterKey(one) !== filterKey(filter)) : [...filters, filter])}>
              <span className="flex-1">{data.length > 1 ? `${table.name}: ${name}` : name}</span>
              <span className="text-muted text-xs">{isOn ? "Remove" : "Add"}</span>
            </MenuItem>
          );
        }),
      )}
    </Menu>
  );
}

interface ShownProps {
  widget: Widget;
  data: Data | undefined;
  chosen: Chosen;
  onChoose?: (filter: Filter, value: string | undefined) => void;
}

function Shown({ widget, data, chosen, onChoose }: ShownProps) {
  const look = APP_LOOK[useDark() ? "dark" : "light"];
  if (widget.type === "text") return <Markdown text={widget.text || "*An empty text*"} />;
  if (!data) return <p className="text-muted">The data of this part was removed.</p>;
  const rows = filtered(data, chosen);
  const title = widget.title || (widget.type === "table" ? data.name : measureName(widget));
  if (widget.type === "stat") {
    const value = statOf(widget, data, rows);
    return (
      <Titled title={title}>
        <p className="text-3xl font-semibold tabular-nums">{value === null ? "–" : number.format(value)}</p>
        {widget.title && <p className="text-muted mt-1 text-xs">{measureName(widget)}</p>}
      </Titled>
    );
  }
  if (widget.type === "table") return <Titled title={title}><Rows widget={widget} data={data} rows={rows} /></Titled>;
  const chart = chartOf(widget, data, rows);
  return (
    <Titled title={title} note={widget.title ? `${measureName(widget)} by ${widget.group}` : `by ${widget.group}`}>
      <div className="h-64">
        {chart.categories.length ? (
          <ChartView data={chart} look={look} onPick={(category) => onChoose?.({ data: data.id, column: widget.group! }, category)} />
        ) : (
          <p className="text-muted">There are no figures for this choice.</p>
        )}
      </div>
    </Titled>
  );
}

const Titled = ({ title, note, children }: { title: string; note?: string; children: ReactNode }) => (
  <>
    <h3 className="truncate font-medium">{title}</h3>
    {note && <p className="text-muted truncate text-xs">{note}</p>}
    <div className="mt-2">{children}</div>
  </>
);

const PAGE = 50;

function Rows({ widget, data, rows }: { widget: Widget; data: Data; rows: Value[][] }) {
  const [sort, setSort] = useState<{ column: number; down: boolean } | null>(null);
  const [shown, setShown] = useState(PAGE);
  const columns = data.columns.map((column, index) => ({ ...column, index })).filter((column) => !widget.columns || widget.columns.includes(column.name));
  const compare = (a: Value | undefined, b: Value | undefined) =>
    typeof a === "number" && typeof b === "number" ? a - b : nameOf(a).localeCompare(nameOf(b), undefined, { numeric: true });
  const sorted = sort ? rows.toSorted((a, b) => compare(a[sort.column], b[sort.column]) * (sort.down ? -1 : 1)) : rows;
  return (
    <div className="max-h-96 overflow-auto">
      <table aria-label={widget.title || data.name} className="w-full text-[13px]">
        <thead className="bg-raised sticky top-0">
          <tr className="border-b">
            {columns.map((column) => {
              const active = sort?.column === column.index;
              return (
                <th key={column.name} aria-sort={active ? (sort.down ? "descending" : "ascending") : undefined} className={cn("py-1.5 pr-4 font-medium", column.type === "number" ? "text-right" : "text-left")}>
                  <button type="button" onClick={() => setSort({ column: column.index, down: active && !sort.down })}>
                    {column.name}
                    {active && (sort.down ? " ↓" : " ↑")}
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.slice(0, shown).map((row, y) => (
            <tr key={y} className="border-b last:border-0">
              {columns.map(({ index, name, type }) => (
                <td key={name} className={cn("py-1.5 pr-4", type === "number" && "text-right tabular-nums")}>
                  {typeof row[index] === "number" ? number.format(row[index]) : row[index]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > shown && (
        <Button size="sm" variant="ghost" onClick={() => setShown(shown + PAGE * 4)}>
          Show more of {rows.length} rows
        </Button>
      )}
    </div>
  );
}
