import { graphlib, layout } from "@dagrejs/dagre";
import type { ExcalidrawElementSkeleton } from "@excalidraw/excalidraw/data/transform";

export interface Diagram {
  style: string;
  nodes: { id: string; label: string; shape: string; group?: string }[];
  links: { source: string; target: string; label?: string }[];
}

/** Numbers of the fonts in the whiteboard. */
export const PLAIN_FONT = 6;
const SIZE = 18;
const LINE = SIZE * 1.35;
const LETTER = SIZE * 0.56;
const PALETTE = [
  ["#dcf0ed", "#0f766e"],
  ["#e1ecfb", "#1f5fae"],
  ["#fdf0c4", "#8a5a00"],
  ["#fbe3ee", "#a02b7a"],
  ["#e8f3dc", "#3f6b12"],
  ["#ece6fb", "#5b3fc4"],
] as const;

/** Breaks a label into lines of about this many letters. */
export function wrap(label: string, letters: number): string[] {
  const lines: string[] = [];
  for (const word of label.split(/\s+/)) {
    const last = lines.at(-1);
    if (last !== undefined && last.length + word.length < letters) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

function sizeOf({ label, shape }: Diagram["nodes"][number]) {
  const lines = wrap(label, 22);
  const width = Math.max(...lines.map((line) => line.length)) * LETTER + 36;
  const height = lines.length * LINE + 28;
  // The text has to fit into the middle of a shape that is not a box.
  const room = shape === "decision" ? 1.75 : shape === "ellipse" ? 1.35 : 1;
  return { width: Math.max(110, width) * room, height: height * room };
}

const SHAPES: Record<string, "rectangle" | "diamond" | "ellipse"> = { decision: "diamond", ellipse: "ellipse" };
const SIDEWAYS = new Set(["mindmap", "process"]);

/** Gives every part of a diagram a place, and draws it with the shapes of the whiteboard. */
export function draw({ style, nodes, links }: Diagram, { x: left = 0, y: top = 0 } = {}): ExcalidrawElementSkeleton[] {
  const groups = [...new Set(nodes.map((node) => node.group ?? "").filter(Boolean))];
  // A frame around every single part says nothing.
  const inGroups = style !== "mindmap" && groups.length > 0 && groups.length < nodes.length;
  const graph = new graphlib.Graph({ compound: true, multigraph: true });
  graph.setGraph({ rankdir: SIDEWAYS.has(style) ? "LR" : "TB", nodesep: 40, ranksep: inGroups ? 100 : 70, edgesep: 20, marginx: 0, marginy: 0 });
  graph.setDefaultEdgeLabel(() => ({}));
  if (inGroups) for (const group of groups) graph.setNode(`group:${group}`, {});
  for (const node of nodes) {
    graph.setNode(node.id, sizeOf(node));
    if (inGroups && node.group) graph.setParent(node.id, `group:${node.group}`);
  }
  links.forEach(({ source, target, label }, index) => {
    const lines = label ? wrap(label, 18) : [];
    graph.setEdge(source, target, { width: Math.max(0, ...lines.map((l) => l.length)) * 9, height: lines.length * 20, labelpos: "c" }, String(index));
  });
  layout(graph);

  // Ids stay apart when a second diagram is put on the same board.
  const board = crypto.randomUUID().slice(0, 8);
  const idOf = (id: string) => `${board}-${id}`;
  const look = { roughness: 0, strokeWidth: 1, fillStyle: "solid" } as const;
  const text = (value: string, fontSize = SIZE) => ({ text: value, fontSize, fontFamily: PLAIN_FONT, strokeColor: "#1e1e1e" });
  const boxes = inGroups
    ? groups.flatMap((group): ExcalidrawElementSkeleton[] => {
        const { x, y, width, height } = graph.node(`group:${group}`);
        const at = { x: left + x - width / 2, y: top + y - height / 2 - 30, width, height: height + 30 };
        return [
          { type: "rectangle", ...at, ...look, backgroundColor: "#f5f7f7", strokeColor: "#9aa9aa", strokeStyle: "dashed", roundness: { type: 3 } },
          { type: "text", x: at.x + 10, y: at.y + 7, ...text(group, 16), strokeColor: "#586768" },
        ];
      })
    : [];
  const shapes = nodes.map((node): ExcalidrawElementSkeleton => {
    const { x, y, width, height } = graph.node(node.id);
    const [fill, stroke] = PALETTE[node.shape === "note" ? 2 : node.group ? groups.indexOf(node.group) % PALETTE.length : 0]!;
    return {
      type: SHAPES[node.shape] ?? "rectangle",
      id: idOf(node.id),
      x: left + x - width / 2,
      y: top + y - height / 2,
      width,
      height,
      ...look,
      backgroundColor: fill,
      strokeColor: stroke,
      roundness: node.shape === "note" ? null : { type: node.shape === "decision" ? 2 : 3 },
      label: text(node.label),
    };
  });
  const arrows = links.map(({ source, target, label }, index): ExcalidrawElementSkeleton => {
    const { points } = graph.edge(source, target, String(index)) as { points: { x: number; y: number }[] };
    const [first] = points;
    return {
      type: "arrow",
      x: left + first!.x,
      y: top + first!.y,
      points: points.map(({ x, y }) => [x - first!.x, y - first!.y]),
      ...look,
      strokeWidth: 2,
      strokeColor: "#586768",
      roundness: { type: 2 },
      endArrowhead: style === "mindmap" ? null : "arrow",
      start: { id: idOf(source) },
      end: { id: idOf(target) },
      ...(label && { label: text(label, 15) }),
    } as ExcalidrawElementSkeleton;
  });
  return [...boxes, ...shapes, ...arrows];
}
