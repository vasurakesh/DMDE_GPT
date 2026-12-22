import { convertToExcalidrawElements, exportToSvg } from "@excalidraw/excalidraw";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/ui/Button";
import { SelectField } from "@/ui/Field";

import { Assistant } from "../Assistant";
import { DIAGRAMS } from "../kinds";
import type { Artifact } from "../queries";
import { type Diagram, draw } from "./diagram";

interface Props {
  artifact: Artifact;
  isEmpty: boolean;
  onInsert: (diagram: Diagram, replace: boolean) => void;
  onClose: () => void;
}

export function WhiteboardAssistant({ artifact, isEmpty, onInsert, onClose }: Props) {
  const [style, setStyle] = useState("flowchart");
  return (
    <Assistant
      artifact={artifact}
      label="What should the diagram show?"
      placeholder="For example: how an order is checked, approved and paid"
      submit="Draw"
      onAsk={(instruction) => ({ action: "diagram", instruction, options: { diagram: style } })}
      onClose={onClose}
      result={(result, done) => {
        const diagram = result.diagram as Diagram;
        const use = (replace: boolean) => {
          onInsert(diagram, replace);
          done();
        };
        return (
          <>
            <Preview diagram={diagram} />
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="primary" onClick={() => use(false)}>
                {isEmpty ? "Insert" : "Insert beside the rest"}
              </Button>
              {!isEmpty && (
                <Button size="sm" onClick={() => use(true)}>
                  Replace everything
                </Button>
              )}
              <Button size="sm" variant="ghost" onClick={done}>
                Discard
              </Button>
            </div>
          </>
        );
      }}
    >
      {(_ask, busy) => (
        <SelectField label="Type of diagram" disabled={busy} value={style} onChange={(e) => setStyle(e.target.value)}>
          {DIAGRAMS.map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </SelectField>
      )}
    </Assistant>
  );
}

function Preview({ diagram }: { diagram: Diagram }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let stop = false;
    void exportToSvg({ elements: convertToExcalidrawElements(draw(diagram)), files: null, exportPadding: 8, skipInliningFonts: true }).then((svg: SVGSVGElement) => {
      if (stop) return;
      svg.removeAttribute("height");
      svg.setAttribute("width", "100%");
      box.current?.replaceChildren(svg);
    });
    return () => {
      stop = true;
    };
  }, [diagram]);
  return <div ref={box} role="img" aria-label="Preview of the diagram" className="max-h-72 overflow-auto rounded border bg-white" />;
}
