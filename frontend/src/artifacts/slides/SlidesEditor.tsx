import {
  ChartColumn,
  Copy,
  Image as ImageIcon,
  LayoutTemplate,
  MonitorPlay,
  Palette,
  Plus,
  Redo2,
  Shapes,
  Sparkles,
  Table as TableIcon,
  Trash2,
  Type,
  Undo2,
} from "lucide-react";
import { type ComponentProps, type ReactNode, useRef, useState } from "react";

import { errorText, type Schema } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Menu, MenuChoices, MenuItem } from "@/ui/Menu";
import { useToast } from "@/ui/Toast";
import { Toolbar, ToolButton, ToolGap } from "@/ui/ToolButton";
import { useHistory, useUndoKeys } from "@/ui/useHistory";

import type { EditorProps } from "../editor";
import { DataDialog } from "./DataDialog";
import { ElementTools } from "./ElementTools";
import { copySlide, fill, fromLayout, move, newId, relayout, type Slide, type SlideElement, type SlidesContent, titleOf, WIDTH } from "./model";
import { useSlideOptions } from "./options";
import { Present } from "./Present";
import { SlidesAssistant } from "./SlidesAssistant";
import { SlideView } from "./SlideView";
import { Stage } from "./Stage";

const icon = "size-4";
const SHAPES = [
  ["rect", "Rectangle"],
  ["roundRect", "Rounded rectangle"],
  ["ellipse", "Ellipse"],
  ["arrow", "Arrow"],
  ["line", "Line"],
] as const;

export default function SlidesEditor({ artifact, content, canEdit, onChange }: EditorProps<SlidesContent>) {
  const history = useHistory<SlidesContent>(content, (now) => onChange(() => now));
  const { theme, slides } = history.now;
  const [place, setPlace] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [typing, setTyping] = useState<string | null>(null);
  const [data, setData] = useState<string | null>(null);
  const [showing, setShowing] = useState(false);
  const [ai, setAi] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  // Which element gets the picture. Null makes a new one.
  const into = useRef<string | null>(null);
  const options = useSlideOptions();
  const layouts = options.data?.layouts ?? [];
  const canUse = useCan()("artifacts.use");
  const toast = useToast();
  useUndoKeys(history, canEdit);

  const index = Math.min(place, slides.length - 1);
  const slide = slides[index];
  const element = slide?.elements.find((one) => one.id === selected);

  const setSlides = (change: (old: Slide[]) => Slide[], merge?: string) => history.set((old) => ({ ...old, slides: change(old.slides) }), merge);
  const change = (values: Partial<Slide> | ((old: Slide) => Partial<Slide>), merge?: string) =>
    setSlides((old) => old.map((one) => (one.id === slide?.id ? { ...one, ...(typeof values === "function" ? values(one) : values) } : one)), merge);
  const changeElement = (id: string, values: Partial<SlideElement>, merge?: string) =>
    change((old) => ({ elements: old.elements.map((one) => (one.id === id ? { ...one, ...values } : one)) }), merge);
  const open = (next: number) => {
    setPlace(next);
    setSelected(null);
    setTyping(null);
  };
  const insert = (made: Slide, at = index + 1) => {
    setSlides((old) => old.toSpliced(at, 0, made));
    open(at);
  };
  const add = (made: SlideElement) => {
    change((old) => ({ elements: [...old.elements, made] }));
    setSelected(made.id);
  };
  const remove = (id: string) => {
    change((old) => ({ elements: old.elements.filter((one) => one.id !== id) }));
    setSelected(null);
  };
  const duplicate = (id: string) => {
    const one = slide?.elements.find((other) => other.id === id);
    if (one) add({ ...structuredClone(one), id: newId(), slot: undefined, role: one.role === "title" ? "body" : one.role, x: one.x + 24, y: one.y + 24 });
  };
  const choosePicture = (target: string | null) => {
    into.current = target;
    picker.current?.click();
  };
  const openElement = (one: SlideElement) => {
    setSelected(one.id);
    if (one.type === "text" || (one.type === "shape" && one.shape !== "line")) setTyping(one.id);
    else if (one.type === "image") choosePicture(one.id);
    else if (one.type !== "shape") setData(one.id);
  };
  const setPicture = async (file: File) => {
    try {
      const made = await upload<Schema["ArtifactFile"]>(`artifacts/${artifact.id}/files`, file, () => undefined);
      const alt = file.name.replace(/\.[^.]+$/, "");
      if (into.current) changeElement(into.current, { asset: made.id, alt });
      else add({ id: newId(), type: "image", asset: made.id, alt, x: 400, y: 200, w: 480, h: 320 });
    } catch (error) {
      toast(errorText(error), true);
    }
  };
  const small = (one: Slide, width: number) => <SlideView slide={one} theme={theme} artifact={artifact.id} scale={width / WIDTH} />;
  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <Toolbar label="Slides">
          {canEdit && (
            <>
              <ToolButton label="Undo" disabled={!history.canUndo} onClick={history.undo}>
                <Undo2 className={icon} />
              </ToolButton>
              <ToolButton label="Redo" disabled={!history.canRedo} onClick={history.redo}>
                <Redo2 className={icon} />
              </ToolButton>
              <ToolGap />
              <Menu align="start" className="w-72" trigger={<MenuButton icon={<Plus className={icon} />} label="New slide" />}>
                <div className="grid grid-cols-2 gap-1">
                  {layouts.map((layout) => (
                    <MenuItem key={layout.id} onSelect={() => insert(fromLayout(layout))}>
                      <span>
                        <span aria-hidden className="mb-1 block overflow-hidden rounded border">
                          <SlideView slide={fromLayout(layout)} theme={theme} artifact={artifact.id} scale={112 / WIDTH} isEditing />
                        </span>
                        {layout.name}
                      </span>
                    </MenuItem>
                  ))}
                </div>
              </Menu>
              {slide && (
                <>
                  <Menu align="start" trigger={<MenuButton icon={<LayoutTemplate className={icon} />} label="Layout" />}>
                    <MenuChoices
                      label="Layout of this slide"
                      value={slide.layout}
                      choices={layouts.map((one) => ({ value: one.id, label: one.name }))}
                      onChange={(id) => {
                        const layout = layouts.find((one) => one.id === id)!;
                        change((old) => relayout(old, layout));
                        setSelected(null);
                      }}
                    />
                  </Menu>
                  <Menu align="start" trigger={<MenuButton icon={<Palette className={icon} />} label="Look" />}>
                    {(options.data?.themes ?? []).map((one) => (
                      <MenuItem key={one.id} onSelect={() => history.set((old) => ({ ...old, theme: one }))}>
                        <span aria-hidden className="flex overflow-hidden rounded border">
                          {[one.background, one.accent, one.series[1]!, one.series[2]!].map((color, n) => (
                            <span key={n} className="h-5 w-3.5" style={{ background: color }} />
                          ))}
                        </span>
                        <span className="flex-1">{one.name}</span>
                        {one.id === theme.id && <span className="text-muted text-xs">now</span>}
                      </MenuItem>
                    ))}
                  </Menu>
                  <ToolGap />
                  <ToolButton
                    label="Text"
                    onClick={() => {
                      const made = fill({ type: "text", role: "body", x: 340, y: 300, w: 600, h: 80, size: 26, color: "text" });
                      add(made);
                      setTyping(made.id);
                    }}
                  >
                    <Type className={icon} />
                  </ToolButton>
                  <ToolButton label="Picture" onClick={() => choosePicture(null)}>
                    <ImageIcon className={icon} />
                  </ToolButton>
                  <ToolButton label="Chart" onClick={() => add(fill({ type: "chart", x: 320, y: 172, w: 640, h: 420 }))}>
                    <ChartColumn className={icon} />
                  </ToolButton>
                  <ToolButton label="Table" onClick={() => add(fill({ type: "table", x: 240, y: 220, w: 800, h: 156 }))}>
                    <TableIcon className={icon} />
                  </ToolButton>
                  <Menu align="start" returnFocus={false} trigger={<MenuButton icon={<Shapes className={icon} />} label="Shape" />}>
                    {SHAPES.map(([shape, name]) => (
                      <MenuItem
                        key={shape}
                        onSelect={() => add({ id: newId(), type: "shape", shape, x: 520, y: 290, w: 240, h: shape === "line" ? 1 : 140, fill: "accent", size: 22 })}
                      >
                        {name}
                      </MenuItem>
                    ))}
                  </Menu>
                </>
              )}
            </>
          )}
          <span className="ml-auto" />
          {canEdit && canUse && (
            <Button size="sm" variant={ai ? "secondary" : "ghost"} aria-pressed={ai} onClick={() => setAi(!ai)}>
              <Sparkles className="text-accent size-4" aria-hidden />
              AI help
            </Button>
          )}
          <Button size="sm" disabled={!slide} onClick={() => setShowing(true)}>
            <MonitorPlay className={icon} aria-hidden />
            Present
          </Button>
        </Toolbar>
        {canEdit && element && (
          <ElementTools
            element={element}
            theme={theme}
            onChange={(values, merge) => changeElement(element.id, values, merge && `${merge}-${element.id}`)}
            onData={() => setData(element.id)}
            onPicture={() => choosePicture(element.id)}
            onDuplicate={() => duplicate(element.id)}
            onRemove={() => remove(element.id)}
            onOrder={(front) =>
              change((old) => ({ elements: move(old.elements, old.elements.findIndex((one) => one.id === element.id), front ? old.elements.length - 1 : 0) }))
            }
          />
        )}
        <div className="flex min-h-0 flex-1 max-md:flex-col-reverse">
          <Thumbnails
            slides={slides}
            open={index}
            canEdit={canEdit}
            draw={(one) => small(one, 144)}
            onOpen={open}
            onMove={(from, to) => {
              setSlides((old) => move(old, from, to));
              open(to);
            }}
            onDuplicate={(at) => insert(copySlide(slides[at]!), at + 1)}
            onRemove={(at) => {
              setSlides((old) => old.toSpliced(at, 1));
              open(Math.max(0, at <= index ? index - 1 : index));
            }}
          />
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            {slide ? (
              <Stage
                key={slide.id}
                slide={slide}
                theme={theme}
                artifact={artifact.id}
                canEdit={canEdit}
                selected={selected}
                typing={typing}
                onSelect={(id) => {
                  setSelected(id);
                  if (id !== typing) setTyping(null);
                }}
                onType={setTyping}
                onChange={changeElement}
                onRemove={remove}
                onDuplicate={duplicate}
                onOpen={openElement}
              />
            ) : (
              <div className="bg-panel flex flex-1 flex-col items-center justify-center gap-3">
                <p className="text-muted">There are no slides.</p>
                {canEdit && layouts[0] && <Button onClick={() => insert(fromLayout(layouts[0]!), 0)}>New slide</Button>}
              </div>
            )}
            {slide && (canEdit || slide.notes) && (
              <textarea
                aria-label="Notes for the speaker"
                placeholder="Notes for the speaker"
                rows={3}
                maxLength={5000}
                readOnly={!canEdit}
                className="shrink-0 resize-none border-t bg-transparent px-4 py-2 outline-none"
                value={slide.notes}
                onChange={(e) => change({ notes: e.target.value }, `notes-${slide.id}`)}
              />
            )}
          </div>
        </div>
      </div>
      {ai && canEdit && (
        <SlidesAssistant
          artifact={artifact}
          theme={theme}
          slide={slide ?? null}
          element={element ?? null}
          layouts={layouts}
          onInsert={(made) => insert(made, slides.length ? index + 1 : 0)}
          onReplace={(made) => {
            change({ ...made, id: slide!.id });
            setSelected(null);
          }}
          onText={(id, text) => changeElement(id, { text })}
          onClose={() => setAi(false)}
        />
      )}
      {data && slide && (
        <DataDialog
          element={slide.elements.find((one) => one.id === data)!}
          onSave={(values) => changeElement(data, values)}
          onClose={() => setData(null)}
        />
      )}
      {showing && (
        <Present
          content={history.now}
          artifact={artifact.id}
          first={index}
          onClose={(at) => {
            setShowing(false);
            open(at);
          }}
        />
      )}
      <input
        ref={picker}
        type="file"
        aria-label="Picture"
        accept="image/png,image/jpeg,image/gif,image/webp"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void setPicture(file);
          event.target.value = "";
        }}
      />
    </div>
  );
}

function MenuButton({ icon: shown, label, ...rest }: { icon: ReactNode; label: string } & ComponentProps<"button">) {
  return (
    <button type="button" className="hover:bg-hover inline-flex h-8 items-center gap-1.5 rounded-md px-2" {...rest}>
      {shown}
      <span className="max-lg:sr-only">{label}</span>
    </button>
  );
}

interface ThumbnailProps {
  slides: Slide[];
  open: number;
  canEdit: boolean;
  draw: (slide: Slide) => ReactNode;
  onOpen: (index: number) => void;
  onMove: (from: number, to: number) => void;
  onDuplicate: (index: number) => void;
  onRemove: (index: number) => void;
}

function Thumbnails({ slides, open, canEdit, draw, onOpen, onMove, onDuplicate, onRemove }: ThumbnailProps) {
  const [dragged, setDragged] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  return (
    <ol
      aria-label="All slides"
      className="flex w-48 shrink-0 flex-col gap-2 overflow-y-auto border-r p-3 max-md:w-full max-md:flex-row max-md:overflow-x-auto max-md:border-t max-md:border-r-0"
    >
      {slides.map((slide, index) => (
        <li
          key={slide.id}
          draggable={canEdit}
          className={cn("group relative flex gap-2", over === index && dragged !== null && dragged !== index && "opacity-50")}
          onDragStart={() => setDragged(index)}
          onDragOver={(event) => {
            if (dragged === null) return;
            event.preventDefault();
            setOver(index);
          }}
          onDragEnd={() => {
            setDragged(null);
            setOver(null);
          }}
          onDrop={(event) => {
            event.preventDefault();
            if (dragged !== null && dragged !== index) onMove(dragged, index);
          }}
        >
          <span className="text-muted w-4 shrink-0 text-right text-xs">{index + 1}</span>
          <button
            type="button"
            aria-label={`Slide ${index + 1}${titleOf(slide) && `: ${titleOf(slide)}`}`}
            aria-current={index === open || undefined}
            className={cn("block h-fit overflow-hidden rounded border", index === open && "outline-accent outline-2")}
            onClick={() => onOpen(index)}
            onKeyDown={(event) => {
              if (!canEdit) return;
              const step = { ArrowUp: -1, ArrowDown: 1 }[event.key];
              if (step && event.altKey && slides[index + step]) {
                event.preventDefault();
                onMove(index, index + step);
              } else if (event.key === "Delete") onRemove(index);
            }}
          >
            {draw(slide)}
          </button>
          {canEdit && (
            <span className="absolute right-1 bottom-1 flex gap-1 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
              <button type="button" aria-label={`Duplicate slide ${index + 1}`} title="Duplicate" className="bg-raised rounded border p-1" onClick={() => onDuplicate(index)}>
                <Copy className="size-3.5" />
              </button>
              <button type="button" aria-label={`Delete slide ${index + 1}`} title="Delete" className="bg-raised rounded border p-1" onClick={() => onRemove(index)}>
                <Trash2 className="size-3.5" />
              </button>
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}
