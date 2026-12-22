import { useRef, useState } from "react";

import { Button } from "@/ui/Button";

import { type Ask, Assistant, TextActions } from "../Assistant";
import type { Artifact } from "../queries";
import type { Slide, SlideElement, Theme } from "./model";
import { WIDTH } from "./model";
import type { Layout } from "./options";
import { SlideView } from "./SlideView";

interface Props {
  artifact: Artifact;
  theme: Theme;
  slide: Slide | null;
  element: SlideElement | null;
  layouts: Layout[];
  onInsert: (slide: Slide) => void;
  onReplace: (slide: Slide) => void;
  onText: (id: string, text: string) => void;
  onClose: () => void;
}

// A quote and a blank slide are quicker by hand, and a picture has to come from the person.
const WRITTEN = new Set(["title", "section", "content", "two", "chart", "table"]);

/** A slide as text, for the model. */
function describe(slide: Slide): string {
  const parts = slide.elements.flatMap((one) => {
    if (one.text?.trim()) return [one.text];
    if (one.rows) return [one.rows.map((row) => row.join(" | ")).join("\n")];
    if (one.chart) return [`Chart "${one.chart.title}": ${JSON.stringify(one.chart)}`];
    return [];
  });
  return [...parts, slide.notes && `Notes: ${slide.notes}`].filter(Boolean).join("\n\n");
}

const toMarkdown = ({ text = "", bullets }: SlideElement) =>
  bullets
    ? text
        .split("\n")
        .map((line) => {
          const words = line.replace(/^\t+/, "");
          return words && `${"  ".repeat(line.length - words.length)}- ${words}`;
        })
        .join("\n")
    : text;

/** Lines for a slide. Its look belongs to the element, so marks for bold or headings go away. */
export function fromMarkdown(markdown: string): string {
  return markdown
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => {
      const [, space = "", words = ""] = /^(\s*)(?:[-*+•]\s+|\d+[.)]\s+|#{1,6}\s+|>\s+)?(.*)$/.exec(line)!;
      return "\t".repeat(Math.min(4, Math.floor(space.replace(/\t/g, "  ").length / 2))) + words.replace(/(\*\*|__|`)(.+?)\1/g, "$2").trim();
    })
    .join("\n");
}

export function SlidesAssistant({ artifact, theme, slide, element, layouts, onInsert, onReplace, onText, onClose }: Props) {
  const [what, setWhat] = useState<"new" | "this">("new");
  const [layout, setLayout] = useState("content");
  const asked = useRef<{ what: "new" | "this" } | { element: string }>({ what: "new" });
  const hasText = !!element?.text?.trim();
  const select = "bg-raised h-8 rounded-lg border px-2 text-[13px]";

  const build = (instruction: string): Ask | string => {
    asked.current = { what };
    if (what === "this" && !slide) return "There is no slide open.";
    return { action: "slide", instruction, text: what === "this" ? describe(slide!) : "", options: { layout } };
  };
  return (
    <Assistant
      artifact={artifact}
      label="What should the slide say?"
      placeholder={what === "new" ? "For example: the three biggest risks and what we do about them" : "For example: make it shorter and add a table"}
      submit={what === "new" ? "Write a slide" : "Change the slide"}
      onAsk={build}
      onClose={onClose}
      result={(result, done) => {
        const { current: about } = asked;
        if ("element" in about) {
          const text = fromMarkdown(result.markdown as string);
          return (
            <>
              <p className="max-h-72 overflow-y-auto text-[13px] whitespace-pre-wrap">{text}</p>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    onText(about.element, text);
                    done();
                  }}
                >
                  Replace
                </Button>
                <Button size="sm" variant="ghost" onClick={done}>
                  Discard
                </Button>
              </div>
            </>
          );
        }
        const made = result.slide as Slide;
        return (
          <>
            <div className="overflow-hidden rounded border">
              <SlideView slide={made} theme={theme} artifact={artifact.id} scale={260 / WIDTH} />
            </div>
            <div className="flex flex-wrap gap-2">
              {about.what === "this" && slide && (
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    onReplace(made);
                    done();
                  }}
                >
                  Replace
                </Button>
              )}
              <Button
                size="sm"
                variant={about.what === "this" ? "secondary" : "primary"}
                onClick={() => {
                  onInsert(made);
                  done();
                }}
              >
                Insert after this one
              </Button>
              <Button size="sm" variant="ghost" onClick={done}>
                Discard
              </Button>
            </div>
          </>
        );
      }}
    >
      {(ask, busy) => (
        <>
          {hasText && element && (
            <div className="space-y-2 border-b pb-4">
              <p className="text-muted text-[13px]">For the selected text:</p>
              <TextActions
                busy={busy}
                onPick={(action, instruction) =>
                  ask(() => {
                    asked.current = { element: element.id };
                    return { action, instruction, text: toMarkdown(element) };
                  })
                }
              />
            </div>
          )}
          <div className="flex gap-2">
            <select aria-label="Which slide" className={select} value={what} onChange={(e) => setWhat(e.target.value as "new" | "this")}>
              <option value="new">A new slide</option>
              <option value="this" disabled={!slide}>
                This slide
              </option>
            </select>
            <select aria-label="Layout" className={`${select} min-w-0 flex-1`} value={layout} onChange={(e) => setLayout(e.target.value)}>
              {layouts
                .filter((one) => WRITTEN.has(one.id))
                .map((one) => (
                  <option key={one.id} value={one.id}>
                    {one.name}
                  </option>
                ))}
            </select>
          </div>
        </>
      )}
    </Assistant>
  );
}
