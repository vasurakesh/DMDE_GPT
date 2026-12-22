import { Brain, ChevronRight } from "lucide-react";
import { useState } from "react";

/** The model's working. Open while it thinks, folded away once the answer starts. */
export function Reasoning({ text, thinking }: { text: string; thinking: boolean }) {
  const [choice, setChoice] = useState<boolean | null>(null);
  const open = choice ?? thinking;
  if (!text) return null;
  return (
    <div className="mb-3">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setChoice(!open)}
        className="text-muted hover:text-ink flex items-center gap-1.5 rounded text-[13px]"
      >
        <Brain className={`size-4 ${thinking ? "text-accent animate-pulse" : ""}`} aria-hidden />
        {thinking ? "Thinking" : "Reasoning"}
        <ChevronRight className={`size-3.5 transition-transform ${open ? "rotate-90" : ""}`} aria-hidden />
      </button>
      {open && (
        <div className="text-muted mt-2 border-l-2 pl-3 text-[13px] leading-relaxed whitespace-pre-wrap">{text}</div>
      )}
    </div>
  );
}
