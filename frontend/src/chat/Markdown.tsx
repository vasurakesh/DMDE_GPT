import { Check, Copy } from "lucide-react";
import { type ComponentProps, memo, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

import { citationMarkers } from "./citationMarkers";

export function useCopy() {
  const [copied, setCopied] = useState(false);
  const copy = async (text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return { copied, copy };
}

function CodeBlock({ children, node, ...rest }: ComponentProps<"pre"> & { node?: unknown }) {
  void node;
  const ref = useRef<HTMLPreElement>(null);
  const { copied, copy } = useCopy();
  const className = (children as { props?: { className?: string } } | undefined)?.props?.className ?? "";
  const language = /language-([\w+#-]+)/.exec(className)?.[1];
  return (
    <div className="bg-code overflow-hidden rounded-lg border">
      <div className="text-muted flex items-center justify-between border-b px-3 py-1.5 text-xs">
        <span>{language ?? "text"}</span>
        <button
          type="button"
          className="hover:text-ink flex items-center gap-1.5"
          onClick={() => copy(ref.current?.textContent ?? "")}
        >
          {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
          {copied ? "Copied" : "Copy code"}
        </button>
      </div>
      <pre ref={ref} className="overflow-x-auto p-3 leading-relaxed" {...rest}>
        {children}
      </pre>
    </div>
  );
}

const components = {
  pre: CodeBlock,
  table: ({ children }: ComponentProps<"table">) => (
    <div className="overflow-x-auto">
      <table className="min-w-full">{children}</table>
    </div>
  ),
  a: ({ children, href }: ComponentProps<"a">) => (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ),
  // The model cannot know of real images, and loading one would call another server.
  img: ({ alt }: ComponentProps<"img">) => <span className="text-muted">[Image: {alt || "not shown"}]</span>,
};

/** Models often write \( \) and \[ \] for mathematics. Code is left as it is. */
export function normalizeMath(text: string): string {
  return text
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/)
    .map((part, index) =>
      index % 2
        ? part
        : part
            .replace(/\\\[([\s\S]+?)\\\]/g, (_, math) => `\n$$\n${math.trim()}\n$$\n`)
            .replace(/\\\((.+?)\\\)/g, (_, math) => `$${math}$`),
    )
    .join("");
}

const NONE: number[] = [];

interface Props {
  text: string;
  /** The citation numbers that can be opened. */
  citations?: number[];
  onCitation?: (number: number) => void;
}

/** Raw HTML in an answer is shown as text, never run. */
export const Markdown = memo(function Markdown({ text, citations = NONE, onCitation }: Props) {
  const all = useMemo(
    () => ({
      ...components,
      // Only citationMarkers makes buttons, because HTML from the model never becomes elements.
      button: ({ value }: ComponentProps<"button">) => (
        <button
          type="button"
          aria-label={`Source ${value}`}
          className="bg-accent-soft text-accent hover:bg-accent hover:text-accent-ink mx-0.5 inline-flex h-[1.35em] min-w-[1.35em] items-center justify-center rounded px-1 align-[0.1em] text-[0.75em] font-semibold tabular-nums"
          onClick={() => onCitation?.(Number(value))}
        >
          {value}
        </button>
      ),
    }),
    [onCitation],
  );
  return (
    <div className="answer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: true }]]}
        rehypePlugins={[rehypeKatex, rehypeHighlight, citationMarkers(citations)]}
        components={all}
      >
        {normalizeMath(text)}
      </ReactMarkdown>
    </div>
  );
});
