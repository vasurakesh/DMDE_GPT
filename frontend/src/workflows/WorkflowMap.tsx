import "@xyflow/react/dist/base.css";

import { Background, Controls, ReactFlow } from "@xyflow/react";
import { useState } from "react";

import type { Run } from "@/agents/queries";
import { Markdown } from "@/chat/Markdown";

import { type Graph, type Step, titleOf, toEdges } from "./graph";
import { nodeTypes, Progress } from "./nodes";

/** The workflow of a run, and how far it is. A click on a step shows what came out of it. */
export default function WorkflowMap({ graph, nodes }: { graph: Record<string, unknown>; nodes: Run["nodes"] }) {
  const shown = graph as unknown as Graph;
  const [open, setOpen] = useState<string | null>(null);
  const step = shown.nodes.find((node) => node.id === open);
  return (
    <section aria-label="Steps of the workflow">
      <div className="h-96 rounded-xl border">
        <Progress value={nodes}>
          <ReactFlow
            defaultNodes={shown.nodes as Step[]}
            defaultEdges={toEdges(shown)}
            nodeTypes={nodeTypes}
            nodesDraggable={false}
            nodesConnectable={false}
            edgesFocusable={false}
            onSelectionChange={({ nodes: selected }) => setOpen(selected[0]?.id ?? null)}
            fitView
            fitViewOptions={{ maxZoom: 1 }}
          >
            <Background />
            <Controls showInteractive={false} />
          </ReactFlow>
        </Progress>
      </div>
      {step && (
        <div className="mt-2 rounded-xl border p-4">
          <h3 className="mb-1 font-semibold">{titleOf(step)}</h3>
          {nodes[step.id]?.text ? (
            <Markdown text={nodes[step.id]!.text} />
          ) : (
            <p className="text-muted">There is no text of this step{nodes[step.id] ? "" : " yet"}.</p>
          )}
        </div>
      )}
    </section>
  );
}
