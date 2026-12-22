import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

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

interface Line {
  text: string;
  start: number;
  end: number;
}

const RULE = /^\|(\s*:?-{3,}:?\s*\|)+\s*$/;
const isRow = (line?: Line) => !!line?.text.startsWith("|");
const cellsOf = (row: string) =>
  row
    .trim()
    .replace(/^\||\|$/g, "")
    .split(/(?<!\\)\|/)
    .map((cell) => cell.trim().replace(/\\\|/g, "|"));

/** Lines of text, and tables, in the order of the document. */
function blocksOf(lines: Line[]): { table: boolean; lines: Line[] }[] {
  const blocks: { table: boolean; lines: Line[] }[] = [];
  let table = false;
  lines.forEach((line, index) => {
    const starts = isRow(line) && RULE.test(lines[index + 1]?.text ?? "");
    const goesOn = table && isRow(line);
    const last = blocks.at(-1);
    if (last && !starts && table === goesOn) last.lines.push(line);
    else blocks.push({ table: starts, lines: [line] });
    table = starts || goesOn;
  });
  return blocks;
}

/** Text with one stretch of it marked. Tables are written in it as Markdown. */
export function MarkedText({ text, start, end }: { text: string; start?: number; end?: number }) {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => root.current?.querySelector("mark, tr[data-testid]")?.scrollIntoView?.({ block: "center" }), []);
  const from = start ?? 0;
  const to = start === undefined ? 0 : (end ?? 0);
  // Offsets come from Python, which counts characters, and JavaScript counts half of an emoji.
  const characters = [...text];
  const slice = (a: number, b: number) => characters.slice(a, Math.max(a, b)).join("");
  let position = 0;
  const lines = text.split("\n").map((line) => {
    const begin = position;
    position += [...line].length + 1;
    return { text: line, start: begin, end: position - 1 };
  });
  return (
    <div ref={root} className="space-y-2 leading-relaxed wrap-anywhere">
      {blocksOf(lines).map((block, index) => {
        const first = block.lines[0]!.start;
        const last = block.lines.at(-1)!.end;
        if (block.table) {
          const [head, , ...rows] = block.lines;
          return (
            <div key={index} className="overflow-x-auto">
              <table className="border text-left text-[13px]">
                <thead className="bg-hover">
                  <tr>
                    {cellsOf(head!.text).map((cell, i) => (
                      <th key={i} className="border px-2 py-1 font-medium">
                        {cell}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => {
                    const marked = row.start < to && row.end > from;
                    return (
                      <tr
                        key={row.start}
                        data-testid={marked ? "highlight" : undefined}
                        className={marked ? "bg-amber-300/45" : ""}
                      >
                        {cellsOf(row.text).map((cell, i) => (
                          <td key={i} className="border px-2 py-1">
                            {cell}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          );
        }
        const a = Math.min(Math.max(from, first), last);
        const b = Math.min(Math.max(to, a), last);
        return (
          <p key={index} className="whitespace-pre-wrap">
            {slice(first, a)}
            {b > a && (
              <mark data-testid="highlight" className="rounded-xs bg-amber-300/45 text-inherit">
                {slice(a, b)}
              </mark>
            )}
            {slice(b, last)}
          </p>
        );
      })}
    </div>
  );
}

/** For a preview of a few lines: tables without their Markdown signs. */
export function previewText(text: string): string {
  const lines = text.split("\n").filter((line) => !RULE.test(line));
  return lines.map((line) => (line.startsWith("|") ? cellsOf(line).join(" · ") : line)).join("\n");
}

export function placeText(place: { heading_path?: string[]; page?: number | null }): string {
  return [...(place.heading_path ?? []), ...(place.page ? [`page ${place.page}`] : [])].join(", ");
}

export const documentLink = (chunk: Chunk) => `/knowledge/documents/${chunk.document}?passage=${chunk.id}`;

/** Where a library or a notebook is found: under Knowledge, or in its project. */
export function PlaceLinks({ project, projectName }: { project?: string | null; projectName?: string | null }) {
  const [to, name] = project ? [`/projects/${project}/sources`, projectName] : ["/knowledge", "Knowledge"];
  return (
    <Link to={to} className="hover:text-ink truncate">
      {name}
    </Link>
  );
}
