import { type PointerEvent, type RefObject, useEffect, useRef, useState } from "react";

import { isTyping } from "@/ui/useHistory";

import { boxOf, fontOf, SlideView, textStyle, useScale } from "./SlideView";
import { HEIGHT, type Slide, type SlideElement, snap, type Theme, WIDTH } from "./model";

interface Props {
  slide: Slide;
  theme: Theme;
  artifact: string;
  canEdit: boolean;
  selected: string | null;
  typing: string | null;
  onSelect: (id: string | null) => void;
  onType: (id: string | null) => void;
  /** Changes with the same `merge` are undone together. */
  onChange: (id: string, values: Partial<SlideElement>, merge?: string) => void;
  onRemove: (id: string) => void;
  onDuplicate: (id: string) => void;
  onOpen: (element: SlideElement) => void;
}

const HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"] as const;
type Handle = (typeof HANDLES)[number];
const SMALLEST = 16;

/** Follows the pointer until it is released. The distances are in units of the slide. */
function follow(event: PointerEvent, scale: number, onMove: (dx: number, dy: number, keep: boolean) => void, onEnd: () => void) {
  const { clientX, clientY } = event;
  const move = (e: globalThis.PointerEvent) => onMove((e.clientX - clientX) / scale, (e.clientY - clientY) / scale, e.shiftKey);
  const end = () => {
    removeEventListener("pointermove", move);
    removeEventListener("pointerup", end);
    removeEventListener("pointercancel", end);
    onEnd();
  };
  addEventListener("pointermove", move);
  addEventListener("pointerup", end);
  addEventListener("pointercancel", end);
}

function resized({ x, y, w, h }: SlideElement, handle: Handle, dx: number, dy: number, keep: boolean, least: number) {
  let [left, top, right, bottom] = [x, y, x + w, y + h];
  if (handle.includes("w")) left = Math.min(right - SMALLEST, left + dx);
  if (handle.includes("e")) right = Math.max(left + SMALLEST, right + dx);
  if (handle.includes("n")) top = Math.min(bottom - least, top + dy);
  if (handle.includes("s")) bottom = Math.max(top + least, bottom + dy);
  if (keep && handle.length === 2) {
    const high = ((right - left) * h) / w;
    if (handle.includes("n")) top = bottom - high;
    else bottom = top + high;
  }
  return { x: Math.round(left), y: Math.round(top), w: Math.round(right - left), h: Math.round(bottom - top) };
}

/** The slide that is open, with everything that can be done with the pointer and the keys. */
export function Stage(props: Props) {
  const { slide, theme, artifact, canEdit, selected, typing, onSelect, onType, onChange } = props;
  const { box, scale } = useScale(24);
  const [guides, setGuides] = useState<{ x?: number; y?: number }>({});
  const count = useRef(0);
  const element = slide.elements.find((one) => one.id === selected);

  useKeys(box, props);
  // The arrow keys and Delete then work on what was just added or chosen.
  useEffect(() => {
    if (selected) box.current?.focus();
  }, [selected, box]);
  const drag = (event: PointerEvent, one: SlideElement) => {
    if (event.button !== 0 || typing === one.id) return;
    onSelect(one.id);
    if (!canEdit) return;
    const merge = `move-${(count.current += 1)}`;
    const others = slide.elements.filter((other) => other.id !== one.id);
    follow(
      event,
      scale,
      (dx, dy) => {
        const { guides: lines, ...at } = snap({ ...one, x: one.x + dx, y: one.y + dy }, others);
        setGuides(lines);
        onChange(one.id, { x: Math.round(at.x), y: Math.round(at.y) }, merge);
      },
      () => setGuides({}),
    );
  };
  const resize = (event: PointerEvent, one: SlideElement, handle: Handle) => {
    event.stopPropagation();
    const merge = `size-${(count.current += 1)}`;
    const least = one.shape === "line" ? 1 : SMALLEST;
    // A picture keeps its shape unless the person asks for another.
    const locked = one.type === "image";
    follow(event, scale, (dx, dy, shift) => onChange(one.id, resized(one, handle, dx, dy, shift !== locked, least), merge), () => undefined);
  };
  return (
    <div
      ref={box}
      role="application"
      aria-label="Slide"
      tabIndex={0}
      className="bg-panel flex min-h-0 min-w-0 flex-1 items-center justify-center overflow-hidden outline-none"
      onPointerDown={(event) => {
        if (event.target === event.currentTarget) onSelect(null);
      }}
    >
      <div className="shadow-lg">
        <SlideView slide={slide} theme={theme} artifact={artifact} scale={scale} hidden={typing} isEditing={canEdit}>
          <div className="absolute inset-0" onPointerDown={() => onSelect(null)} />
          {slide.elements.map((one) => (
            <div
              key={one.id}
              data-element={one.type}
              className={canEdit ? "hover:outline-accent/50 cursor-move touch-none hover:outline-2" : undefined}
              // A thin line is hard to hit, so its place is a little larger.
              style={one.shape === "line" ? { ...boxOf(one), padding: 8, margin: -8, boxSizing: "content-box" } : boxOf(one)}
              onPointerDown={(event) => drag(event, one)}
              onDoubleClick={() => canEdit && props.onOpen(one)}
            />
          ))}
          {guides.x !== undefined && <div className="bg-accent absolute" style={{ left: guides.x, top: 0, width: 2, height: HEIGHT }} />}
          {guides.y !== undefined && <div className="bg-accent absolute" style={{ top: guides.y, left: 0, height: 2, width: WIDTH }} />}
          {element && canEdit && (
            <div className="pointer-events-none" style={{ ...boxOf(element), outline: `${2 / scale}px solid var(--accent)` }}>
              {typing !== element.id &&
                HANDLES.map((handle) => (
                  <span
                    key={handle}
                    className="bg-raised border-accent pointer-events-auto absolute touch-none rounded-sm"
                    style={{ ...placeOf(handle), width: 10 / scale, height: 10 / scale, borderWidth: 2 / scale, cursor: `${handle}-resize`, transform: "translate(-50%, -50%)" }}
                    onPointerDown={(event) => resize(event, element, handle)}
                  />
                ))}
            </div>
          )}
          {element && typing === element.id && (
            <TypeArea key={element.id} element={element} theme={theme} onChange={(text) => onChange(element.id, { text }, `text-${element.id}`)} onDone={() => onType(null)} />
          )}
        </SlideView>
      </div>
    </div>
  );
}

const placeOf = (handle: Handle) => ({
  left: handle.includes("w") ? 0 : handle.includes("e") ? "100%" : "50%",
  top: handle.includes("n") ? 0 : handle.includes("s") ? "100%" : "50%",
});

interface TypeProps {
  element: SlideElement;
  theme: Theme;
  onChange: (text: string) => void;
  onDone: () => void;
}

function TypeArea({ element, theme, onChange, onDone }: TypeProps) {
  const area = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    area.current?.focus();
    area.current?.select();
  }, []);
  return (
    <textarea
      ref={area}
      aria-label={element.role === "title" ? "Title of the slide" : "Text on the slide"}
      value={element.text ?? ""}
      className="resize-none outline-none"
      style={{
        ...boxOf(element),
        ...textStyle(element, theme),
        fontFamily: fontOf(theme),
        tabSize: 2,
        background: element.type === "shape" ? theme.accent : theme.background,
        color: element.type === "shape" ? theme.onAccent : theme.text,
      }}
      onChange={(e) => onChange(e.target.value)}
      onBlur={onDone}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Escape") onDone();
        if (event.key === "Tab") {
          event.preventDefault();
          indent(event.currentTarget, event.shiftKey, onChange);
        }
      }}
    />
  );
}

/** Tab moves a line one level in, and Shift+Tab one out. */
function indent(area: HTMLTextAreaElement, out: boolean, onChange: (text: string) => void) {
  const { value, selectionStart: at } = area;
  const start = value.lastIndexOf("\n", at - 1) + 1;
  if (out && value[start] !== "\t") return;
  onChange(out ? value.slice(0, start) + value.slice(start + 1) : `${value.slice(0, start)}\t${value.slice(start)}`);
  requestAnimationFrame(() => area.setSelectionRange(at + (out ? -1 : 1), at + (out ? -1 : 1)));
}

const STEPS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

function useKeys(box: RefObject<HTMLDivElement | null>, props: Props) {
  const now = useRef(props);
  now.current = props;
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      const { slide, selected, canEdit, onChange, onRemove, onDuplicate, onSelect, onOpen } = now.current;
      const element = slide.elements.find((one) => one.id === selected);
      if (!element || !canEdit || isTyping(event.target)) return;
      if (event.target !== document.body && !box.current?.contains(event.target as Node)) return;
      const step = STEPS[event.key];
      if (step) {
        const far = event.shiftKey ? 1 : 8;
        onChange(element.id, { x: element.x + step[0] * far, y: element.y + step[1] * far }, `keys-${element.id}`);
      } else if (event.key === "Delete" || event.key === "Backspace") onRemove(element.id);
      else if (event.key.toLowerCase() === "d" && (event.ctrlKey || event.metaKey)) onDuplicate(element.id);
      else if (event.key === "Enter") onOpen(element);
      else if (event.key === "Escape") onSelect(null);
      else return;
      event.preventDefault();
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, [box]);
}
