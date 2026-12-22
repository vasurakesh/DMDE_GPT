import { type Editor, Extension, type JSONContent } from "@tiptap/core";
import { MarkdownManager } from "@tiptap/markdown";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";

import { accepted } from "./model";
import { extensions } from "./schema";

const key = new PluginKey<DecorationSet>("target");

/** The part that the AI model works on. It stays visible, and moves along when the text changes. */
export const Target = Extension.create({
  name: "target",
  addProseMirrorPlugins: () => [
    new Plugin<DecorationSet>({
      key,
      state: {
        init: () => DecorationSet.empty,
        apply(tr, old) {
          const range = tr.getMeta(key) as { from: number; to: number } | null | undefined;
          if (range === undefined) return old.map(tr.mapping, tr.doc);
          return range ? DecorationSet.create(tr.doc, [Decoration.inline(range.from, range.to, { class: "ai-target" })]) : DecorationSet.empty;
        },
      },
      props: { decorations: (state) => key.getState(state) },
    }),
  ],
});

export function markTarget(editor: Editor, range: { from: number; to: number } | null) {
  if (!editor.isDestroyed) editor.view.dispatch(editor.state.tr.setMeta(key, range).setMeta("addToHistory", false));
}

export const targetOf = (editor: Editor) => key.getState(editor.state)?.find()[0];

let manager: MarkdownManager | undefined;
const markdown = () => (manager ??= new MarkdownManager({ extensions: extensions("") }));

export const toMarkdown = (content: JSONContent) => markdown().serialize(accepted(content) ?? { type: "doc", content: [] });

export const fromMarkdown = (text: string) => markdown().parse(text).content ?? [];

export interface Selected {
  from: number;
  to: number;
  /** Part of one paragraph, and not whole blocks. */
  isInline: boolean;
  text: string;
}

/** What is selected, in Markdown. More than one paragraph means all of each of them. */
export function selected(editor: Editor): Selected | null {
  const { selection, doc } = editor.state;
  if (selection.empty) return null;
  const { $from, $to } = selection;
  if ($from.sameParent($to) && $from.parent.isTextblock) {
    const { from, to } = selection;
    const content = doc.slice(from, to).content.toJSON() ?? [];
    return { from, to, isInline: true, text: toMarkdown({ type: "doc", content: [{ type: "paragraph", content }] }) };
  }
  const range = $from.blockRange($to);
  const from = range?.start ?? selection.from;
  const to = range?.end ?? selection.to;
  return { from, to, isInline: false, text: toMarkdown(doc.cut(from, to).toJSON()) };
}

const inlineOf = (blocks: JSONContent[]) => (blocks.length === 1 && blocks[0]!.type === "paragraph" ? blocks[0]!.content : undefined);

export function replaceWith(editor: Editor, text: string, { from, to, isInline }: Omit<Selected, "text">) {
  const blocks = fromMarkdown(text);
  const inline = isInline ? inlineOf(blocks) : undefined;
  editor.chain().focus().insertContentAt({ from, to }, inline ?? blocks).run();
}

/** After the block that holds this place. */
export function insertAfter(editor: Editor, text: string, position: number) {
  const place = editor.state.doc.resolve(position);
  const { parent } = editor.state.selection.$from;
  const isEmpty = editor.state.selection.empty && parent.isTextblock && !parent.content.size && place.parent === parent;
  if (isEmpty) return replaceWith(editor, text, { from: place.before(), to: place.after(), isInline: false });
  editor.chain().focus().insertContentAt(place.depth ? place.after(1) : position, fromMarkdown(text)).run();
}
