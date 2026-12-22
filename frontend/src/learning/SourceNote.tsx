import { BookOpen, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import type { LearningSource } from "./queries";

/** Where a card or an answer comes from. The words were taken from the document as they stand there. */
export function SourceNote({ source }: { source?: LearningSource }) {
  if (!source) return null;
  if (source.is_hidden) return <p className="text-muted text-[13px]">It comes from a document that you cannot open.</p>;
  const to = `/knowledge/documents/${source.document}${source.chunk ? `?passage=${source.chunk}` : ""}`;
  return (
    <figure className="border-l-2 pl-3 text-left text-[13px]">
      {source.quote && <blockquote className="text-muted line-clamp-4 whitespace-pre-line">“{source.quote}”</blockquote>}
      <figcaption className="mt-1 flex flex-wrap items-center gap-x-2">
        <Link to={to} className="text-accent inline-flex items-center gap-1 underline">
          <BookOpen className="size-3.5" aria-hidden />
          {source.title}
          {source.page ? `, page ${source.page}` : ""}
        </Link>
        {source.is_weak && (
          <span className="text-warning inline-flex items-center gap-1">
            <TriangleAlert className="size-3.5" aria-hidden />
            Please check: the passage may not support this
          </span>
        )}
      </figcaption>
    </figure>
  );
}
