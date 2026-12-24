import type { Edge, Node } from "@xyflow/react";

export type NodeKind = "input" | "agent" | "condition" | "approval" | "output";

export interface InputField {
  name: string;
  label: string;
  long: boolean;
}

/** The fields of all kinds together. Each kind uses some of them. */
export interface NodeData extends Record<string, unknown> {
  title: string;
  fields?: InputField[];
  agent?: string | null;
  skill?: string | null;
  task?: string;
  text?: string;
  test?: string;
  value?: string;
  question?: string;
  show?: string;
  save?: boolean;
}

export type Step = Node<NodeData, NodeKind>;

export interface Graph {
  nodes: { id: string; type: NodeKind; position: { x: number; y: number }; data: NodeData }[];
  edges: { id: string; source: string; target: string; branch: string }[];
}

export const KIND_NAMES: Record<NodeKind, string> = {
  input: "Start",
  agent: "Agent",
  condition: "Condition",
  approval: "Ask me",
  output: "Result",
};

export const titleOf = (node: Pick<Step, "id" | "data" | "type">) => node.data.title || KIND_NAMES[node.type ?? "agent"];

export const TESTS = [
  { value: "contains", label: "contains" },
  { value: "not_contains", label: "does not contain" },
  { value: "empty", label: "is empty" },
  { value: "ask", label: "fits this, as the AI model sees it" },
];

const NEW: Record<NodeKind, Omit<NodeData, "title">> = {
  input: { fields: [{ name: "topic", label: "Topic", long: false }] },
  agent: { agent: null, skill: null, task: "" },
  condition: { text: "", test: "contains", value: "" },
  approval: { question: "", show: "" },
  output: { text: "", save: true },
};

/** A name that texts can use, such as {{step_2}}. It never changes, so that they stay right. */
export function newStep(kind: NodeKind, others: Step[], position: { x: number; y: number }): Step {
  let number = others.length;
  while (others.some((node) => node.id === `step_${number}`)) number += 1;
  return { id: kind === "input" ? "start" : `step_${number}`, type: kind, position, data: { title: "", ...structuredClone(NEW[kind]) } };
}

export const edgeId = (source: string, branch: string, target: string) => `${source}-${branch || "next"}-${target}`;

export function newEdge(source: string, target: string, branch = ""): Edge {
  return { id: edgeId(source, branch, target), source, target, sourceHandle: branch || null, label: branch || undefined };
}

export const toEdges = (graph: Graph): Edge[] => graph.edges.map((e) => newEdge(e.source, e.target, e.branch));

export function toGraph(nodes: Step[], edges: Edge[]): Graph {
  return {
    nodes: nodes.map(({ id, type, position, data }) => ({
      id,
      type: type!,
      position: { x: Math.round(position.x), y: Math.round(position.y) },
      data,
    })),
    edges: edges.map(({ source, target, sourceHandle }) => ({
      id: edgeId(source, sourceHandle ?? "", target),
      source,
      target,
      branch: sourceHandle ?? "",
    })),
  };
}

/** All steps that run before this one, nearest first. */
export function stepsBefore(id: string, edges: Pick<Edge, "source" | "target">[]): string[] {
  const found: string[] = [];
  const look = (target: string) => {
    for (const { source } of edges.filter((edge) => edge.target === target)) {
      if (found.includes(source)) continue;
      found.push(source);
      look(source);
    }
  };
  look(id);
  return found;
}

/** An arrow back to an earlier step would make the workflow run in a circle. */
export const canConnect = (source: string, target: string, edges: Edge[], nodes: Step[]) =>
  source !== target &&
  nodes.find((node) => node.id === target)?.type !== "input" &&
  !stepsBefore(source, edges).includes(target);

export const EMPTY_GRAPH: Graph = {
  nodes: [
    { id: "start", type: "input", position: { x: 0, y: 0 }, data: { title: "", ...NEW.input } },
    { id: "step_1", type: "agent", position: { x: 0, y: 150 }, data: { title: "First step", agent: null, skill: null, task: "" } },
    { id: "step_2", type: "output", position: { x: 0, y: 300 }, data: { title: "", text: "{{step_1}}", save: true } },
  ],
  edges: [
    { id: "start-next-step_1", source: "start", target: "step_1", branch: "" },
    { id: "step_1-next-step_2", source: "step_1", target: "step_2", branch: "" },
  ],
};
