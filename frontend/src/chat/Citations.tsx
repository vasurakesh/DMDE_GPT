import { ExternalLink, TriangleAlert, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link } from "react-router";

import type { Schema } from "@/api/client";
import { documentLink, MarkedText, PageImage, placeText, previewText } from "@/knowledge/Place";
import { useChunk } from "@/knowledge/queries";
import { IconButton } from "@/ui/IconButton";
import { Notice, QueryState } from "@/ui/State";

export type Citation = Schema["Citation"];

/** The numbered list below an answer. */
export function CitationList({ citations, onOpen }: { citations: Citation[]; onOpen: (citation: Citation) => void }) {
  if (citations.length === 0) return null;
  return (
    <section aria-label="Sources of this answer" className="mt-4">
      <h3 className="text-muted mb-1.5 text-[13px] font-medium">Sources</h3>
      <ol className="flex flex-wrap gap-1.5">
        {citations.map((citation) => (
          <li key={citation.number} className="max-w-full">
            <button
              type="button"
              disabled={!citation.is_available}
              className="bg-raised hover:border-accent flex max-w-full items-center gap-1.5 rounded-lg border px-2 py-1 text-left text-[13px] disabled:opacity-60"
              onClick={() => onOpen(citation)}
            >
              <span className="text-accent font-semibold tabular-nums">{citation.number}</span>
              {citation.is_available ? (
                <>
                  <span className="truncate">{citation.title}</span>
                  {citation.page && <span className="text-muted shrink-0">page {citation.page}</span>}
                </>
              ) : (
                <span>No longer available to you</span>
              )}
              {citation.is_weak && (
                <span className="text-warning flex shrink-0 items-center gap-1">
                  <TriangleAlert className="size-3.5" aria-hidden />
                  weak match
                </span>
              )}
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** The cited place in its document, beside the conversation. */
export function CitationPanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const query = useChunk(citation.chunk);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => panel.current?.focus(), [citation]);
  return (
    <aside
      ref={panel}
      tabIndex={-1}
      aria-label="Source"
      className="bg-canvas flex w-full flex-col border-l outline-none max-lg:fixed max-lg:inset-0 max-lg:z-30 lg:w-[44%] lg:max-w-2xl"
      onKeyDown={(event) => event.key === "Escape" && onClose()}
    >
      <header className="flex items-start gap-2 border-b px-4 py-3">
        <span className="bg-accent-soft text-accent mt-0.5 grid size-6 shrink-0 place-items-center rounded text-[13px] font-semibold">
          {citation.number}
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate font-semibold">{citation.title}</h2>
          <p className="text-muted text-[13px]">{placeText(citation)}</p>
        </div>
        <IconButton label="Close source" onClick={onClose}>
          <X className="size-4" />
        </IconButton>
      </header>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
        {citation.is_weak && (
          <Notice tone="warning">This passage may not support the statement. Read it before you rely on it.</Notice>
        )}
        <QueryState query={query}>
          {(chunk) => (
            <>
              <blockquote className="border-accent line-clamp-6 border-l-3 pl-3 whitespace-pre-line">
                {previewText(chunk.text)}
              </blockquote>
              <Link to={documentLink(chunk)} className="text-accent inline-flex items-center gap-1.5 underline">
                <ExternalLink className="size-4" aria-hidden />
                Open the document here
              </Link>
              {chunk.page ? (
                <PageImage key={chunk.id} version={chunk.version} page={chunk.page} boxes={chunk.boxes} />
              ) : (
                <MarkedText text={chunk.text} />
              )}
            </>
          )}
        </QueryState>
      </div>
    </aside>
  );
}
