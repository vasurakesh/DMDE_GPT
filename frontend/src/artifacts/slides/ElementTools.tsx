import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  AlignVerticalJustifyCenter,
  AlignVerticalJustifyEnd,
  AlignVerticalJustifyStart,
  Baseline,
  Bold,
  BringToFront,
  Copy,
  Image as ImageIcon,
  Italic,
  List,
  PaintBucket,
  SendToBack,
  Table as TableIcon,
  Trash2,
} from "lucide-react";

import { CHART_TYPES, type ChartType } from "@/charts/ChartView";
import { Toolbar, ColorChoice, ToolButton, ToolGap } from "@/ui/ToolButton";

import { colorOf, type SlideElement, type Theme, THEME_COLORS } from "./model";

const icon = "size-4";
const field = "bg-raised h-7 rounded border px-1.5 text-[13px]";

interface Props {
  element: SlideElement;
  theme: Theme;
  onChange: (values: Partial<SlideElement>, merge?: string) => void;
  onData: () => void;
  onPicture: () => void;
  onDuplicate: () => void;
  onRemove: () => void;
  onOrder: (front: boolean) => void;
}

/** What can be set for the element that is selected. */
export function ElementTools({ element, theme, onChange, onData, onPicture, onDuplicate, onRemove, onOrder }: Props) {
  const { type, chart } = element;
  const isShape = type === "shape";
  const hasText = type === "text" || (isShape && element.shape !== "line");
  const colors = [
    ...THEME_COLORS.map(([value, label]) => ({ value, label, shown: theme[value] })),
    ...theme.series.slice(0, 6).map((value, n) => ({ value, label: `Colour ${n + 1}`, shown: value })),
  ];
  const align = element.align ?? (isShape ? "center" : "left");
  const valign = element.valign ?? (isShape ? "middle" : "top");
  return (
    <Toolbar label="Selected element">
      {(hasText || type === "table") && (
        <label className="flex items-center gap-1.5 text-[13px]">
          Size
          <input
            type="number"
            min={8}
            max={200}
            className={`${field} w-16`}
            value={element.size ?? 24}
            onChange={(e) => Number(e.target.value) > 0 && onChange({ size: Number(e.target.value) }, "size")}
          />
        </label>
      )}
      {hasText && (
        <>
          <ToolButton label="Bold" active={element.bold} onClick={() => onChange({ bold: !element.bold })}>
            <Bold className={icon} />
          </ToolButton>
          <ToolButton label="Italic" active={element.italic} onClick={() => onChange({ italic: !element.italic })}>
            <Italic className={icon} />
          </ToolButton>
          <ToolButton label="Bullets" active={element.bullets} onClick={() => onChange({ bullets: !element.bullets })}>
            <List className={icon} />
          </ToolButton>
          <ColorChoice label="Text colour" value={element.color} choices={colors} onChange={(color) => onChange({ color: color ?? undefined }, "color")}>
            <Baseline className={icon} />
          </ColorChoice>
          <ToolGap />
          {(["left", "center", "right"] as const).map((side) => {
            const Icon = { left: AlignLeft, center: AlignCenter, right: AlignRight }[side];
            return (
              <ToolButton key={side} label={{ left: "Left", center: "Centre", right: "Right" }[side]} active={align === side} onClick={() => onChange({ align: side })}>
                <Icon className={icon} />
              </ToolButton>
            );
          })}
          {(["top", "middle", "bottom"] as const).map((side) => {
            const Icon = { top: AlignVerticalJustifyStart, middle: AlignVerticalJustifyCenter, bottom: AlignVerticalJustifyEnd }[side];
            return (
              <ToolButton key={side} label={{ top: "Top", middle: "Middle", bottom: "Bottom" }[side]} active={valign === side} onClick={() => onChange({ valign: side })}>
                <Icon className={icon} />
              </ToolButton>
            );
          })}
        </>
      )}
      {(type === "text" || isShape) && (
        <ColorChoice
          label={element.shape === "line" ? "Colour of the line" : "Fill"}
          value={element.fill}
          choices={colors.map((one) => ({ ...one, shown: colorOf(theme, one.value, "accent") }))}
          none={type === "text" ? "No fill" : undefined}
          onChange={(fill) => onChange({ fill: fill ?? undefined }, "fill")}
        >
          <PaintBucket className={icon} />
        </ColorChoice>
      )}
      {chart && (
        <>
          <select aria-label="Type of chart" className={field} value={chart.type} onChange={(e) => onChange({ chart: { ...chart, type: e.target.value as ChartType } })}>
            {CHART_TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <input
            aria-label="Title of the chart"
            placeholder="Title of the chart"
            maxLength={200}
            className={`${field} w-52`}
            value={chart.title ?? ""}
            onChange={(e) => onChange({ chart: { ...chart, title: e.target.value } }, "chart-title")}
          />
        </>
      )}
      {type === "table" && (
        <label className="flex items-center gap-1.5 px-2 text-[13px]">
          <input type="checkbox" checked={element.header !== false} onChange={(e) => onChange({ header: e.target.checked })} />
          Header row
        </label>
      )}
      {(chart || type === "table") && (
        <ToolButton label="Edit the data" onClick={onData}>
          <TableIcon className={icon} />
          <span className="text-[13px]">Data</span>
        </ToolButton>
      )}
      {type === "image" && (
        <>
          <ToolButton label="Choose another picture" onClick={onPicture}>
            <ImageIcon className={icon} />
            <span className="text-[13px]">{element.asset ? "Replace" : "Choose"}</span>
          </ToolButton>
          <input
            aria-label="Description of the picture"
            placeholder="Description"
            maxLength={300}
            className={`${field} w-52`}
            value={element.alt ?? ""}
            onChange={(e) => onChange({ alt: e.target.value }, "alt")}
          />
        </>
      )}
      <ToolGap />
      <ToolButton label="To the front" onClick={() => onOrder(true)}>
        <BringToFront className={icon} />
      </ToolButton>
      <ToolButton label="To the back" onClick={() => onOrder(false)}>
        <SendToBack className={icon} />
      </ToolButton>
      <ToolButton label="Duplicate the element" onClick={onDuplicate}>
        <Copy className={icon} />
      </ToolButton>
      <ToolButton label="Delete the element" onClick={onRemove}>
        <Trash2 className={icon} />
      </ToolButton>
    </Toolbar>
  );
}
