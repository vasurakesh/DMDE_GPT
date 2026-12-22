import type { JSONContent } from "@tiptap/core";

export interface PageSetup {
  size: string;
  landscape: boolean;
  /** Millimetres. */
  margin: number;
  header: string;
  footer: string;
  numbers: boolean;
}

export interface DocumentContent {
  doc: JSONContent;
  page: PageSetup;
  /** Who suggested each change, and when. */
  suggestions: Record<string, { author: string; at: string }>;
}

/** Millimetres. The server knows the same sizes. */
export const PAGE_SIZES: Record<string, [number, number]> = {
  A4: [210, 297],
  Letter: [215.9, 279.4],
  A3: [297, 420],
  Legal: [215.9, 355.6],
};

export const FIRST_PAGE: PageSetup = { size: "A4", landscape: false, margin: 25, header: "", footer: "", numbers: false };

const PIXELS = 96 / 25.4;

export function pageWidth({ size, landscape }: PageSetup): number {
  const [width, height] = PAGE_SIZES[size] ?? PAGE_SIZES.A4!;
  return Math.round((landscape ? height : width) * PIXELS);
}

export const inPixels = (millimetres: number) => Math.round(millimetres * PIXELS);

export interface Suggested {
  id: number | string;
  kind: "insertion" | "deletion" | "modification";
  text: string;
  pos: number;
}

interface NodeLike {
  marks: readonly { type: { name: string }; attrs: Record<string, unknown> }[];
  isText: boolean;
  text?: string;
  textContent: string;
}

/** The suggested changes in reading order. What was replaced has two parts with the same id. */
export function suggestionsIn(doc: { descendants: (visit: (node: NodeLike, pos: number) => void) => void }): Suggested[] {
  const found: Suggested[] = [];
  doc.descendants((node, pos) => {
    for (const mark of node.marks) {
      const kind = mark.type.name;
      if (kind !== "insertion" && kind !== "deletion" && kind !== "modification") continue;
      const id = mark.attrs.id as number | string;
      const text = (node.isText ? node.text : node.textContent)?.replace(/\u200b/g, "") ?? "";
      const known = found.find((one) => one.id === id && one.kind === kind);
      if (!known) found.push({ id, kind, text, pos });
      else if (node.isText && !known.text.includes(text)) known.text += text;
    }
  });
  return found;
}

/** The text as if every change had been accepted, for the model. */
export function accepted(node: JSONContent): JSONContent | null {
  if (node.marks?.some((mark) => mark.type === "deletion")) return null;
  const drop = new Set(["insertion", "modification", "comment"]);
  const marks = node.marks?.filter((mark) => !drop.has(mark.type));
  const content = node.content?.map(accepted).filter((child) => child !== null);
  return { ...node, ...(node.marks && { marks }), ...(node.content && { content }) };
}
