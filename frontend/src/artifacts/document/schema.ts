import {
  applySuggestion,
  applySuggestions,
  isSuggestChangesEnabled,
  revertSuggestion,
  revertSuggestions,
  suggestChanges,
  suggestChangesKey,
  toggleSuggestChanges,
  transformToSuggestionTransaction,
} from "@handlewithcare/prosemirror-suggest-changes";
import { type AnyExtension, type Command, Extension, Mark, mergeAttributes, Node } from "@tiptap/core";
import { Blockquote } from "@tiptap/extension-blockquote";
import { Document } from "@tiptap/extension-document";
import { Highlight } from "@tiptap/extension-highlight";
import { BulletList, ListItem, ListKeymap, OrderedList } from "@tiptap/extension-list";
import { Subscript } from "@tiptap/extension-subscript";
import { Superscript } from "@tiptap/extension-superscript";
import { Table, TableCell, TableHeader, TableRow } from "@tiptap/extension-table";
import { TextAlign } from "@tiptap/extension-text-align";
import { Color, FontFamily, FontSize, TextStyle } from "@tiptap/extension-text-style";
import { CharacterCount, Placeholder } from "@tiptap/extensions";
import StarterKit from "@tiptap/starter-kit";

import { assetUrl } from "../queries";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    pageBreak: { insertPageBreak: () => ReturnType };
    suggestions: {
      toggleTracking: () => ReturnType;
      acceptChange: (id: number | string) => ReturnType;
      rejectChange: (id: number | string) => ReturnType;
      acceptAllChanges: () => ReturnType;
      rejectAllChanges: () => ReturnType;
    };
    commentMark: {
      markComment: (id: string, range: { from: number; to: number }) => ReturnType;
      unmarkComment: (id: string) => ReturnType;
    };
  }
}

/** Whole blocks can be suggested too, so everything that holds blocks allows these marks. */
const CHANGES = "insertion deletion modification";

const parseId = (element: HTMLElement) => {
  try {
    const id = JSON.parse(element.dataset.id ?? "");
    return typeof id === "number" || typeof id === "string" ? { id } : false;
  } catch {
    return false;
  }
};

const Insertion = Mark.create({
  name: "insertion",
  inclusive: false,
  excludes: CHANGES,
  addAttributes: () => ({ id: { rendered: false } }),
  parseHTML: () => [{ tag: "ins[data-id]", getAttrs: parseId }],
  renderHTML: ({ mark }) => ["ins", { "data-id": JSON.stringify(mark.attrs.id) }, 0],
  // A text for the model or the clipboard has the changes as if they were accepted.
  renderMarkdown: (node, helpers) => helpers.renderChildren(node),
});

const Deletion = Mark.create({
  name: "deletion",
  inclusive: false,
  excludes: CHANGES,
  addAttributes: () => ({ id: { rendered: false } }),
  parseHTML: () => [{ tag: "del[data-id]", priority: 60, getAttrs: parseId }],
  renderHTML: ({ mark }) => ["del", { "data-id": JSON.stringify(mark.attrs.id) }, 0],
  renderMarkdown: () => "",
});

/** A change of formatting. The words are the same. */
const Modification = Mark.create({
  name: "modification",
  inclusive: false,
  excludes: "insertion deletion",
  addAttributes: () => ({
    id: { rendered: false },
    type: { default: "mark", rendered: false },
    attrName: { default: null, rendered: false },
    previousValue: { default: null, rendered: false },
    newValue: { default: null, rendered: false },
  }),
  renderHTML: ({ mark }) => ["span", { "data-change": "format", "data-id": JSON.stringify(mark.attrs.id) }, 0],
  renderMarkdown: (node, helpers) => helpers.renderChildren(node),
});

const Suggestions = Extension.create({
  name: "suggestions",
  addProseMirrorPlugins: () => [suggestChanges()],
  dispatchTransaction({ transaction, next }) {
    const { state } = this.editor.view;
    const skip = transaction.getMeta("history$") || "skip" in (transaction.getMeta(suggestChangesKey) ?? {});
    const track = transaction.docChanged && !skip && isSuggestChangesEnabled(state);
    next(track ? transformToSuggestionTransaction(transaction, state) : transaction);
  },
  addCommands() {
    // These commands dispatch on their own, so they do not take part in a chain.
    const { editor } = this;
    const run = (command: typeof applySuggestions): Command => ({ tr }) => {
      tr.setMeta("preventDispatch", true);
      command(editor.view.state, (tr) => editor.view.dispatch(tr.setMeta(suggestChangesKey, { skip: true })));
      return true;
    };
    return {
      toggleTracking: () => ({ tr }) => {
        tr.setMeta("preventDispatch", true);
        return toggleSuggestChanges(editor.view.state, editor.view.dispatch.bind(editor.view));
      },
      acceptChange: (id) => run(applySuggestion(id)),
      rejectChange: (id) => run(revertSuggestion(id)),
      acceptAllChanges: () => run(applySuggestions),
      rejectAllChanges: () => run(revertSuggestions),
    };
  },
});

/** Marks the words that a comment is about. The comment itself is stored beside the document. */
const CommentMark = Mark.create({
  name: "comment",
  inclusive: false,
  excludes: "",
  addAttributes: () => ({ id: { rendered: false } }),
  parseHTML: () => [],
  renderHTML: ({ mark }) => ["span", { "data-comment": mark.attrs.id }, 0],
  renderMarkdown: (node, helpers) => helpers.renderChildren(node),
  addCommands() {
    const { type, name } = this;
    return {
      markComment:
        (id, { from, to }) =>
        ({ tr }) => {
          tr.addMark(from, to, type.create({ id })).setMeta(suggestChangesKey, { skip: true });
          return true;
        },
      unmarkComment:
        (id) =>
        ({ tr }) => {
          tr.doc.descendants((node, pos) => {
            const found = node.marks.find((mark) => mark.type.name === name && mark.attrs.id === id);
            if (found) tr.removeMark(pos, pos + node.nodeSize, found);
          });
          tr.setMeta(suggestChangesKey, { skip: true });
          return true;
        },
    };
  },
});

const PageBreak = Node.create({
  name: "pageBreak",
  group: "block",
  atom: true,
  parseHTML: () => [{ tag: "div[data-page-break]" }],
  renderHTML: () => ["div", { "data-page-break": "", "aria-label": "Page break" }],
  renderMarkdown: () => "",
  addCommands: () => ({
    insertPageBreak:
      () =>
      ({ chain }) =>
        chain().insertContent([{ type: "pageBreak" }, { type: "paragraph" }]).run(),
  }),
  addKeyboardShortcuts() {
    return { "Mod-Enter": () => this.editor.commands.insertPageBreak() };
  },
});

const ASSET = "asset:";

/** Only pictures that were uploaded to this document. One from another address is left out. */
export const Picture = Node.create<{ artifact: string }>({
  name: "image",
  group: "block",
  atom: true,
  draggable: true,
  addOptions: () => ({ artifact: "" }),
  addAttributes: () => ({
    asset: { default: null },
    alt: { default: "" },
    width: { default: null },
    align: { default: "left" },
  }),
  parseHTML: () => [
    {
      tag: "img[data-asset]",
      getAttrs: ({ dataset, ...image }) => ({
        asset: dataset.asset,
        alt: image.getAttribute?.("alt") ?? "",
        width: Number(dataset.width) || null,
        align: dataset.align ?? "left",
      }),
    },
  ],
  renderHTML({ node }) {
    const { asset, alt, width, align } = node.attrs;
    if (!asset) return ["div", { "data-missing": "" }, `[Picture: ${alt || "not available"}]`];
    return [
      "img",
      mergeAttributes({
        src: assetUrl(this.options.artifact, asset),
        alt,
        width,
        "data-asset": asset,
        "data-align": align,
        "data-width": width,
      }),
    ];
  },
  // The model gets the address of a picture and has to repeat it, or else the picture is lost.
  renderMarkdown: (node) => `![${node.attrs?.alt ?? ""}](${ASSET}${node.attrs?.asset ?? ""})`,
  markdownTokenName: "image",
  parseMarkdown: (token, helpers) => {
    const asset = token.href?.startsWith(ASSET) ? token.href.slice(ASSET.length) : null;
    return helpers.createNode("image", { asset: asset || null, alt: token.text ?? "" });
  },
});

const cellColor = {
  backgroundColor: {
    default: null,
    parseHTML: (element: HTMLElement) => element.style.backgroundColor || null,
    renderHTML: ({ backgroundColor }: { backgroundColor?: string }) =>
      backgroundColor ? { style: `background-color: ${backgroundColor}` } : {},
  },
};

const Cell = TableCell.extend({
  marks: CHANGES,
  addAttributes() {
    return { ...this.parent?.(), ...cellColor };
  },
});
const HeaderCell = TableHeader.extend({
  marks: CHANGES,
  addAttributes() {
    return { ...this.parent?.(), ...cellColor };
  },
});

export function extensions(artifact: string): AnyExtension[] {
  return [
    StarterKit.configure({
      document: false,
      blockquote: false,
      bulletList: false,
      orderedList: false,
      listItem: false,
      listKeymap: false,
      heading: { levels: [1, 2, 3, 4] },
      link: { openOnClick: false, defaultProtocol: "https", protocols: ["mailto", "tel"] },
    }),
    Document.extend({ marks: CHANGES }),
    Blockquote.extend({ marks: CHANGES }),
    BulletList.extend({ marks: CHANGES }),
    OrderedList.extend({ marks: CHANGES }),
    ListItem.extend({ marks: CHANGES }),
    ListKeymap,
    Table.extend({ marks: CHANGES }).configure({ resizable: false }),
    TableRow.extend({ marks: CHANGES }),
    HeaderCell,
    Cell,
    TextStyle,
    Color,
    FontFamily,
    FontSize,
    Highlight.configure({ multicolor: true }),
    Subscript,
    Superscript,
    TextAlign.configure({ types: ["heading", "paragraph"], alignments: ["left", "center", "right", "justify"] }),
    Picture.configure({ artifact }),
    PageBreak,
    CommentMark,
    Insertion,
    Deletion,
    Modification,
    Suggestions,
    CharacterCount,
    Placeholder.configure({ placeholder: "Start writing" }),
  ];
}
