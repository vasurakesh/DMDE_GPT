import { useEffect, useRef, useState } from "react";

import type { Chunk } from "./queries";

/** A picture of a page, with the cited lines marked. */
export function PageImage({ version, page, boxes = [] }: { version: string; page: number; boxes?: number[][] }) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const mark = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (state === "ready") mark.current?.scrollIntoView?.({ block: "center" });
  }, [state]);
  if (state === "failed") return <p className="text-muted p-10 text-center">This page cannot be shown.</p>;
  return (
    <div className={`relative overflow-hidden rounded border bg-white ${state === "loading" ? "aspect-[1/1.4]" : ""}`}>
      <img
        src={`/api/knowledge/versions/${version}/pages/${page}`}
        alt={`Page ${page}`}
        className="block w-full"
        onLoad={() => setState("ready")}
        onError={() => setState("failed")}
      />
      {state === "ready" &&
        boxes.map(([left = 0, top = 0, right = 0, bottom = 0], index) => (
          <div
            key={index}
            ref={index === 0 ? mark : undefined}
            data-testid="highlight"
            className="absolute rounded-xs bg-amber-300/35 outline-2 outline-amber-500/70"
            style={{
              left: `${left * 100}%`,
              top: `${top * 100}%`,
              width: `${(right - left) * 100}%`,
              height: `${(bottom - top) * 100}%`,
            }}
          />
        ))}
    </div>
  );
}

/** Text with one stretch of it marked. */
export function MarkedText({ text, start, end }: { text: string; start?: number; end?: number }) {
  const mark = useRef<HTMLElement>(null);
  useEffect(() => mark.current?.scrollIntoView?.({ block: "center" }), []);
  // Offsets come from Python, which counts characters, and JavaScript counts half of an emoji.
  const characters = start === undefined ? [] : [...text];
  return (
    <p className="leading-relaxed wrap-anywhere whitespace-pre-wrap">
      {start === undefined ? (
        text
      ) : (
        <>
          {characters.slice(0, start).join("")}
          <mark ref={mark} data-testid="highlight" className="rounded-xs bg-amber-300/45 text-inherit">
            {characters.slice(start, end).join("")}
          </mark>
          {characters.slice(end).join("")}
        </>
      )}
    </p>
  );
}

export function placeText(place: { heading_path?: string[]; page?: number | null }): string {
  return [...(place.heading_path ?? []), ...(place.page ? [`page ${place.page}`] : [])].join(", ");
}

export const documentLink = (chunk: Chunk) => `/knowledge/documents/${chunk.document}?passage=${chunk.id}`;
