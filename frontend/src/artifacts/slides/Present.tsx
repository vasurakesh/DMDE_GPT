import { ChevronLeft, ChevronRight, StickyNote, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { IconButton } from "@/ui/IconButton";

import type { SlidesContent } from "./model";
import { SlideView, useScale } from "./SlideView";

interface Props {
  content: SlidesContent;
  artifact: string;
  first: number;
  onClose: (index: number) => void;
}

const FORWARD = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]);
const BACK = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);

/** The slides on the whole screen. */
export function Present({ content, artifact, first, onClose }: Props) {
  const [index, setIndex] = useState(first);
  const [notes, setNotes] = useState(false);
  const { box, scale } = useScale();
  const whole = useRef<HTMLDivElement>(null);
  const last = content.slides.length - 1;
  const slide = content.slides[index]!;
  const close = useRef(() => onClose(index));
  close.current = () => onClose(index);

  useEffect(() => {
    const element = whole.current!;
    element.focus();
    // Some browsers refuse this. The slides then fill the window.
    void element.requestFullscreen?.().catch(() => undefined);
    let entered = false;
    const changed = () => {
      if (document.fullscreenElement) entered = true;
      else if (entered) close.current();
    };
    document.addEventListener("fullscreenchange", changed);
    return () => {
      document.removeEventListener("fullscreenchange", changed);
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    };
  }, []);
  const go = (step: number) => setIndex((old) => Math.min(last, Math.max(0, old + step)));
  return (
    <div
      ref={whole}
      role="dialog"
      aria-label="Presentation"
      aria-modal="true"
      tabIndex={-1}
      className="group fixed inset-0 z-50 flex flex-col bg-black outline-none"
      onKeyDown={(event) => {
        if (FORWARD.has(event.key)) go(1);
        else if (BACK.has(event.key)) go(-1);
        else if (event.key === "Home") setIndex(0);
        else if (event.key === "End") setIndex(last);
        else if (event.key === "Escape") onClose(index);
        else return;
        event.preventDefault();
      }}
    >
      <div ref={box} className="flex min-h-0 flex-1 items-center justify-center" onClick={() => go(1)}>
        <SlideView slide={slide} theme={content.theme} artifact={artifact} scale={scale} />
      </div>
      {notes && <p className="max-h-48 overflow-y-auto bg-neutral-900 p-4 text-base whitespace-pre-wrap text-neutral-100">{slide.notes || "This slide has no notes."}</p>}
      <div className="dark bg-raised text-ink absolute right-4 bottom-4 flex items-center gap-1 rounded-lg p-1 opacity-0 transition-opacity group-hover:opacity-90 focus-within:opacity-100">
        <IconButton label="Back" disabled={index === 0} onClick={() => go(-1)}>
          <ChevronLeft className="size-4" />
        </IconButton>
        <span role="status" className="px-1 text-[13px]">
          {index + 1} / {last + 1}
        </span>
        <IconButton label="Next" disabled={index === last} onClick={() => go(1)}>
          <ChevronRight className="size-4" />
        </IconButton>
        <IconButton label="Notes" aria-pressed={notes} onClick={() => setNotes(!notes)}>
          <StickyNote className="size-4" />
        </IconButton>
        <IconButton label="End" onClick={() => onClose(index)}>
          <X className="size-4" />
        </IconButton>
      </div>
    </div>
  );
}
