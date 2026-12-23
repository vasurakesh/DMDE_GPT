import type { ChartData } from "@/charts/ChartView";

/** Every slide measures 1280 by 720 units, whatever its size on the screen. */
export const WIDTH = 1280;
export const HEIGHT = 720;

export interface Theme {
  id: string;
  name: string;
  background: string;
  surface: string;
  text: string;
  muted: string;
  accent: string;
  onAccent: string;
  series: string[];
  font: string;
}

export interface Box {
  slot?: string;
  type: "text" | "image" | "chart" | "table" | "shape";
  x: number;
  y: number;
  w: number;
  h: number;
  role?: string;
  size?: number;
  bold?: boolean;
  italic?: boolean;
  color?: string;
  align?: "left" | "center" | "right";
  valign?: "top" | "middle" | "bottom";
  bullets?: boolean;
  fill?: string;
  stroke?: string;
}

export interface SlideElement extends Box {
  id: string;
  /** Tabs at the beginning of a line are its level. */
  text?: string;
  chart?: ChartData;
  rows?: string[][];
  header?: boolean;
  shape?: "rect" | "roundRect" | "ellipse" | "line" | "arrow";
  asset?: string | null;
  alt?: string;
}

export interface Slide {
  id: string;
  layout: string;
  background?: string | null;
  notes: string;
  elements: SlideElement[];
}

export interface SlidesContent {
  theme: Theme;
  slides: Slide[];
}

export const newId = () => crypto.randomUUID().replaceAll("-", "").slice(0, 12);

const NAMED = ["background", "surface", "text", "muted", "accent", "onAccent"] as const;
export type ThemeColor = (typeof NAMED)[number];
export const THEME_COLORS: [ThemeColor, string][] = [
  ["text", "Text"],
  ["muted", "Quiet text"],
  ["accent", "Accent"],
  ["onAccent", "On the accent"],
  ["surface", "Surface"],
  ["background", "Background"],
];

/** A name of the theme, or a colour of its own. */
export function colorOf(theme: Theme, value: string | null | undefined, fallback: ThemeColor): string {
  if (value && NAMED.includes(value as ThemeColor)) return theme[value as ThemeColor];
  return value || theme[fallback];
}

export const titleOf = (slide: Slide) =>
  slide.elements.find((one) => one.type === "text" && one.role === "title")?.text?.trim() ||
  slide.elements.find((one) => one.type === "text")?.text?.split("\n")[0]?.trim() ||
  "";

const EMPTY_CHART: ChartData = { type: "bar", title: "", categories: ["A", "B", "C"], series: [{ name: "Series 1", values: [3, 5, 4] }] };

/** An element for a place of a layout, with nothing in it yet. */
export function fill(box: Box): SlideElement {
  const element: SlideElement = { ...box, id: newId() };
  if (box.type === "text") return { ...element, text: "" };
  if (box.type === "chart") return { ...element, chart: structuredClone(EMPTY_CHART) };
  if (box.type === "table") return { ...element, rows: [["", "", ""], ["", "", ""], ["", "", ""]], header: true, size: 20, h: 156 };
  if (box.type === "image") return { ...element, asset: null, alt: "" };
  return element;
}

export function fromLayout(layout: { id: string; background?: string; boxes: Box[] }): Slide {
  return { id: newId(), layout: layout.id, background: layout.background ?? null, notes: "", elements: layout.boxes.map(fill) };
}

const isEmpty = ({ type, text, asset }: SlideElement) => (type === "text" && !text?.trim()) || (type === "image" && !asset);

/** Another layout for a slide. What it has moves to the new places, and nothing is lost. */
export function relayout(slide: Slide, layout: { id: string; background?: string; boxes: Box[] }): Slide {
  const left = slide.elements.filter((one) => !isEmpty(one));
  const take = (box: Box) => {
    const at = left.findIndex((one) => one.type === box.type && one.slot === box.slot);
    const index = at >= 0 ? at : left.findIndex((one) => one.type === box.type && one.slot && !layout.boxes.some((b) => b.slot === one.slot));
    return index >= 0 ? left.splice(index, 1)[0]! : null;
  };
  const placed = layout.boxes.map((box) => {
    const old = take(box);
    return old ? { ...old, ...box, ...(box.type === "table" && { h: old.h }) } : fill(box);
  });
  return { ...slide, layout: layout.id, background: layout.background ?? null, elements: [...placed, ...left] };
}

export const copySlide = (slide: Slide): Slide => ({
  ...structuredClone(slide),
  id: newId(),
  elements: slide.elements.map((one) => ({ ...structuredClone(one), id: newId() })),
});

export function move<T>(list: T[], from: number, to: number): T[] {
  const next = [...list];
  const [taken] = next.splice(from, 1);
  next.splice(to, 0, taken!);
  return next;
}

const SNAP = 7;
type Rect = Pick<Box, "x" | "y" | "w" | "h">;

/** Moves a box a little, so that an edge or the middle lines up with something. */
export function snap(rect: Rect, others: Rect[]): Rect & { guides: { x?: number; y?: number } } {
  const near = (edges: number[], lines: number[]) => {
    let best: { shift: number; line: number } | null = null;
    for (const line of lines) {
      for (const edge of edges) {
        const shift = line - edge;
        if (Math.abs(shift) <= SNAP && (!best || Math.abs(shift) < Math.abs(best.shift))) best = { shift, line };
      }
    }
    return best;
  };
  const across = near([rect.x, rect.x + rect.w / 2, rect.x + rect.w], [72, WIDTH / 2, WIDTH - 72, ...others.flatMap((o) => [o.x, o.x + o.w / 2, o.x + o.w])]);
  const down = near([rect.y, rect.y + rect.h / 2, rect.y + rect.h], [48, HEIGHT / 2, HEIGHT - 48, ...others.flatMap((o) => [o.y, o.y + o.h / 2, o.y + o.h])]);
  return { ...rect, x: rect.x + (across?.shift ?? 0), y: rect.y + (down?.shift ?? 0), guides: { x: across?.line, y: down?.line } };
}
