import type { Editor } from "@tiptap/react";
import { useEditorState } from "@tiptap/react";
import {
  AlignCenter,
  AlignJustify,
  AlignLeft,
  AlignRight,
  Baseline,
  Bold,
  ChevronDown,
  Code,
  FilePlus2,
  FileSliders,
  Highlighter,
  Image as ImageIcon,
  Italic,
  Link as LinkIcon,
  List,
  ListOrdered,
  MessageSquarePlus,
  MessageSquareText,
  Minus,
  Plus,
  Quote,
  Redo2,
  RemoveFormatting,
  SeparatorHorizontal,
  SquareCode,
  Strikethrough,
  Subscript,
  Superscript,
  Table as TableIcon,
  Trash2,
  Underline,
  Undo2,
} from "lucide-react";

import { cn } from "@/ui/cn";
import { Menu, MenuItem, MenuSeparator } from "@/ui/Menu";
import { ColorChoice, ToolButton, ToolGap } from "@/ui/ToolButton";

const icon = "size-4";
const select = "hover:bg-hover h-8 rounded-md bg-transparent px-1.5";
// Fonts that Office has, or that it replaces with one of the same width.
const FONTS = ["Calibri", "Arial", "Times New Roman", "Cambria", "Courier New"];
const SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72];
export const TEXT_COLORS = [
  ["#152021", "Black"],
  ["#586768", "Grey"],
  ["#b42318", "Red"],
  ["#c2570c", "Orange"],
  ["#8a5a00", "Brown"],
  ["#18703c", "Green"],
  ["#0f766e", "Teal"],
  ["#1f5fae", "Blue"],
  ["#4f46e5", "Indigo"],
  ["#7c3aed", "Violet"],
  ["#a02b7a", "Magenta"],
  ["#ffffff", "White"],
].map(([value, label]) => ({ value: value!, label: label!, shown: value! }));
export const FILL_COLORS = [
  ["#fef08a", "Yellow"],
  ["#bbf7d0", "Green"],
  ["#bae6fd", "Blue"],
  ["#fbcfe8", "Pink"],
  ["#fed7aa", "Orange"],
  ["#ddd6fe", "Violet"],
  ["#e6f2f0", "Light teal"],
  ["#f3f4f6", "Light grey"],
].map(([value, label]) => ({ value: value!, label: label!, shown: value! }));

interface Props {
  editor: Editor;
  tracking: boolean;
  panel: string | null;
  onImage: () => void;
  onLink: () => void;
  onPage: () => void;
  onComment: () => void;
  onPanel: () => void;
}

export function DocumentToolbar({ editor, tracking, panel, onImage, onLink, onPage, onComment, onPanel }: Props) {
  const now = useEditorState({
    editor,
    selector: ({ editor: e }) => {
      const style = e.getAttributes("textStyle");
      const level = [1, 2, 3, 4].find((n) => e.isActive("heading", { level: n }));
      return {
        block: level ? `h${level}` : "p",
        font: (style.fontFamily as string | undefined)?.split(",")[0]?.replace(/["']/g, "") ?? "",
        size: String(style.fontSize ?? "").replace(/p[tx]$/, ""),
        color: (style.color as string) ?? null,
        highlight: (e.getAttributes("highlight").color as string) ?? null,
        bold: e.isActive("bold"),
        italic: e.isActive("italic"),
        underline: e.isActive("underline"),
        strike: e.isActive("strike"),
        link: e.isActive("link"),
        bullets: e.isActive("bulletList"),
        numbers: e.isActive("orderedList"),
        quote: e.isActive("blockquote"),
        code: e.isActive("codeBlock"),
        table: e.isActive("table"),
        align: ["center", "right", "justify"].find((a) => e.isActive({ textAlign: a })) ?? "left",
        undo: e.can().undo(),
        redo: e.can().redo(),
        selected: !e.state.selection.empty,
        image: e.isActive("image") ? e.getAttributes("image") : null,
      };
    },
  });
  const run = () => editor.chain().focus();
  const Align = { left: AlignLeft, center: AlignCenter, right: AlignRight, justify: AlignJustify }[now.align]!;
  const cell = (color: string | null) => run().setCellAttribute("backgroundColor", color).run();
  return (
    <div role="toolbar" aria-label="Formatting" className="flex flex-wrap items-center gap-0.5 border-b px-2 py-1">
      <ToolButton label="Undo" disabled={!now.undo} onClick={() => run().undo().run()}>
        <Undo2 className={icon} />
      </ToolButton>
      <ToolButton label="Redo" disabled={!now.redo} onClick={() => run().redo().run()}>
        <Redo2 className={icon} />
      </ToolButton>
      <ToolGap />
      <select
        aria-label="Paragraph style"
        className={select}
        value={now.block}
        onChange={(e) => {
          const level = Number(e.target.value.slice(1)) as 1 | 2 | 3 | 4;
          if (e.target.value === "p") run().setParagraph().run();
          else run().setHeading({ level }).run();
        }}
      >
        <option value="p">Text</option>
        <option value="h1">Heading 1</option>
        <option value="h2">Heading 2</option>
        <option value="h3">Heading 3</option>
        <option value="h4">Heading 4</option>
      </select>
      <select
        aria-label="Font"
        className={cn(select, "w-24")}
        value={now.font}
        onChange={(e) => (e.target.value ? run().setFontFamily(e.target.value).run() : run().unsetFontFamily().run())}
      >
        <option value="">Font</option>
        {(now.font && !FONTS.includes(now.font) ? [now.font, ...FONTS] : FONTS).map((font) => (
          <option key={font}>{font}</option>
        ))}
      </select>
      <select
        aria-label="Font size"
        className={cn(select, "w-16")}
        value={now.size}
        onChange={(e) => (e.target.value ? run().setFontSize(`${e.target.value}pt`).run() : run().unsetFontSize().run())}
      >
        <option value="">Size</option>
        {(now.size && !SIZES.includes(Number(now.size)) ? [Number(now.size), ...SIZES] : SIZES).map((size) => (
          <option key={size}>{size}</option>
        ))}
      </select>
      <ToolGap />
      <ToolButton label="Bold" active={now.bold} onClick={() => run().toggleBold().run()}>
        <Bold className={icon} />
      </ToolButton>
      <ToolButton label="Italic" active={now.italic} onClick={() => run().toggleItalic().run()}>
        <Italic className={icon} />
      </ToolButton>
      <ToolButton label="Underline" active={now.underline} onClick={() => run().toggleUnderline().run()}>
        <Underline className={icon} />
      </ToolButton>
      <ColorChoice
        label="Text colour"
        value={now.color}
        choices={TEXT_COLORS}
        none="Automatic"
        onChange={(color) => (color ? run().setColor(color).run() : run().unsetColor().run())}
      >
        <Baseline className={icon} />
      </ColorChoice>
      <ColorChoice
        label="Highlight"
        value={now.highlight}
        choices={FILL_COLORS}
        none="No highlight"
        onChange={(color) => (color ? run().setHighlight({ color }).run() : run().unsetHighlight().run())}
      >
        <Highlighter className={icon} />
      </ColorChoice>
      <Menu
        align="start"
        returnFocus={false}
        trigger={
          <button type="button" aria-label="More formatting" className="hover:bg-hover h-8 rounded-md px-1">
            <ChevronDown className={icon} />
          </button>
        }
      >
        <MenuItem icon={<Strikethrough className={icon} />} onSelect={() => run().toggleStrike().run()}>
          Strikethrough
        </MenuItem>
        <MenuItem icon={<Superscript className={icon} />} onSelect={() => run().toggleSuperscript().run()}>
          Superscript
        </MenuItem>
        <MenuItem icon={<Subscript className={icon} />} onSelect={() => run().toggleSubscript().run()}>
          Subscript
        </MenuItem>
        <MenuItem icon={<Code className={icon} />} onSelect={() => run().toggleCode().run()}>
          Code
        </MenuItem>
        <MenuSeparator />
        <MenuItem icon={<RemoveFormatting className={icon} />} onSelect={() => run().unsetAllMarks().run()}>
          Clear formatting
        </MenuItem>
      </Menu>
      <ToolGap />
      <ToolButton label="Bulleted list" active={now.bullets} onClick={() => run().toggleBulletList().run()}>
        <List className={icon} />
      </ToolButton>
      <ToolButton label="Numbered list" active={now.numbers} onClick={() => run().toggleOrderedList().run()}>
        <ListOrdered className={icon} />
      </ToolButton>
      <Menu
        align="start"
        returnFocus={false}
        trigger={
          <button type="button" aria-label="Alignment" className="hover:bg-hover inline-flex h-8 items-center rounded-md px-1.5">
            <Align className={icon} />
            <ChevronDown className="size-3" />
          </button>
        }
      >
        <MenuItem icon={<AlignLeft className={icon} />} onSelect={() => run().unsetTextAlign().run()}>
          Left
        </MenuItem>
        <MenuItem icon={<AlignCenter className={icon} />} onSelect={() => run().setTextAlign("center").run()}>
          Centre
        </MenuItem>
        <MenuItem icon={<AlignRight className={icon} />} onSelect={() => run().setTextAlign("right").run()}>
          Right
        </MenuItem>
        <MenuItem icon={<AlignJustify className={icon} />} onSelect={() => run().setTextAlign("justify").run()}>
          Justify
        </MenuItem>
      </Menu>
      <ToolButton label="Link" active={now.link} disabled={!now.selected && !now.link} onClick={onLink}>
        <LinkIcon className={icon} />
      </ToolButton>
      <Menu
        align="start"
        returnFocus={false}
        trigger={
          <button type="button" className="hover:bg-hover inline-flex h-8 items-center gap-1 rounded-md px-1.5">
            <Plus className={icon} aria-hidden />
            Insert
          </button>
        }
      >
        <MenuItem icon={<ImageIcon className={icon} />} onSelect={onImage}>
          Picture
        </MenuItem>
        <MenuItem
          icon={<TableIcon className={icon} />}
          onSelect={() => run().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}
        >
          Table
        </MenuItem>
        <MenuItem icon={<Quote className={icon} />} onSelect={() => run().toggleBlockquote().run()}>
          Quotation
        </MenuItem>
        <MenuItem icon={<SquareCode className={icon} />} onSelect={() => run().toggleCodeBlock().run()}>
          Block of code
        </MenuItem>
        <MenuItem icon={<Minus className={icon} />} onSelect={() => run().setHorizontalRule().run()}>
          Line
        </MenuItem>
        <MenuItem icon={<SeparatorHorizontal className={icon} />} onSelect={() => run().insertPageBreak().run()}>
          Page break
        </MenuItem>
      </Menu>
      {now.table && (
        <Menu
          align="start"
          returnFocus={false}
          trigger={
            <button type="button" className="hover:bg-hover inline-flex h-8 items-center gap-1 rounded-md px-1.5">
              <TableIcon className={icon} aria-hidden />
              Table
            </button>
          }
        >
          <MenuItem onSelect={() => run().addRowBefore().run()}>Row above</MenuItem>
          <MenuItem onSelect={() => run().addRowAfter().run()}>Row below</MenuItem>
          <MenuItem onSelect={() => run().addColumnBefore().run()}>Column to the left</MenuItem>
          <MenuItem onSelect={() => run().addColumnAfter().run()}>Column to the right</MenuItem>
          <MenuSeparator />
          <MenuItem onSelect={() => run().mergeOrSplit().run()}>Merge or split cells</MenuItem>
          <MenuItem onSelect={() => run().toggleHeaderRow().run()}>Header row on or off</MenuItem>
          <MenuItem onSelect={() => cell("#e6f2f0")}>Colour the cell</MenuItem>
          <MenuItem onSelect={() => cell(null)}>Remove the colour</MenuItem>
          <MenuSeparator />
          <MenuItem onSelect={() => run().deleteRow().run()}>Delete the row</MenuItem>
          <MenuItem onSelect={() => run().deleteColumn().run()}>Delete the column</MenuItem>
          <MenuItem danger icon={<Trash2 className={icon} />} onSelect={() => run().deleteTable().run()}>
            Delete the table
          </MenuItem>
        </Menu>
      )}
      {now.image && <ImageTools editor={editor} attrs={now.image} />}
      <ToolGap />
      <ToolButton label="Comment on the selection" disabled={!now.selected} onClick={onComment}>
        <MessageSquarePlus className={icon} />
      </ToolButton>
      <ToolButton label="Track changes" active={tracking} onClick={() => editor.commands.toggleTracking()}>
        <FilePlus2 className={icon} />
        <span className="max-2xl:sr-only">Track changes</span>
      </ToolButton>
      <ToolButton label="Comments and changes" active={panel === "review"} onClick={onPanel}>
        <MessageSquareText className={icon} />
      </ToolButton>
      <ToolButton label="Page, header and footer" onClick={onPage}>
        <FileSliders className={icon} />
      </ToolButton>
    </div>
  );
}

function ImageTools({ editor, attrs }: { editor: Editor; attrs: Record<string, unknown> }) {
  const set = (values: Record<string, unknown>) => editor.chain().focus().updateAttributes("image", values).run();
  return (
    <>
      <ToolGap />
      <label className="flex items-center gap-1.5 text-[13px]">
        Width
        <input
          type="number"
          min={20}
          max={1600}
          step={10}
          className="bg-raised h-7 w-18 rounded border px-1.5"
          value={(attrs.width as number) ?? ""}
          placeholder="Auto"
          onChange={(e) => editor.commands.updateAttributes("image", { width: Number(e.target.value) || null })}
        />
      </label>
      {(["left", "center", "right"] as const).map((align) => {
        const Icon = { left: AlignLeft, center: AlignCenter, right: AlignRight }[align];
        const name = { left: "left", center: "to the centre", right: "right" }[align];
        return (
          <ToolButton key={align} label={`Picture ${name}`} active={attrs.align === align} onClick={() => set({ align })}>
            <Icon className={icon} />
          </ToolButton>
        );
      })}
      <input
        aria-label="Description of the picture"
        placeholder="Description"
        className="bg-raised h-7 w-36 rounded border px-1.5 text-[13px]"
        value={(attrs.alt as string) ?? ""}
        onChange={(e) => editor.commands.updateAttributes("image", { alt: e.target.value })}
      />
    </>
  );
}
