import { canConnect, EMPTY_GRAPH, insertStep, newEdge, newStep, type Step, stepsBefore, toEdges, toGraph } from "./graph";

const nodes = EMPTY_GRAPH.nodes as Step[];
const edges = toEdges(EMPTY_GRAPH);

test("a graph stays the same on its way through the editor", () => {
  expect(toGraph(nodes, edges)).toEqual(EMPTY_GRAPH);
  const branch = newEdge("step_1", "step_2", "yes");
  expect(toGraph(nodes, [branch]).edges).toEqual([
    { id: "step_1-yes-step_2", source: "step_1", target: "step_2", branch: "yes" },
  ]);
});

test("a new step has a name of its own", () => {
  const left = nodes.filter((node) => node.id !== "step_1");
  expect(newStep("agent", left, { x: 0, y: 0 }).id).toBe("step_3");
});

test("a step can use what came before it", () => {
  expect(stepsBefore("step_2", edges)).toEqual(["step_1", "start"]);
  expect(stepsBefore("start", edges)).toEqual([]);
});

test("arrows cannot lead back", () => {
  expect(canConnect("step_2", "step_1", edges, nodes)).toBe(false);
  expect(canConnect("step_1", "start", edges, nodes)).toBe(false);
  expect(canConnect("step_1", "step_1", edges, nodes)).toBe(false);
  expect(canConnect("start", "step_2", edges, nodes)).toBe(true);
});

test("a new step goes between the chosen one and what follows it", () => {
  const { nodes, edges } = { nodes: EMPTY_GRAPH.nodes as Step[], edges: toEdges(EMPTY_GRAPH) };
  const chosen = nodes.find((node) => node.type === "agent")!;
  const made = insertStep("approval", nodes, edges, chosen);
  const step = made.nodes.find((node) => node.selected)!;
  expect(step.data.show).toBe(`{{${chosen.id}}}`);
  const arrows = made.edges.map((edge) => [edge.source, edge.target]);
  const result = nodes.find((node) => node.type === "output")!;
  expect(arrows).toEqual([["start", chosen.id], [chosen.id, step.id], [step.id, result.id]]);
  expect(made.nodes.find((node) => node.id === result.id)!.position.y).toBeGreaterThan(step.position.y);

  // Without a chosen step it stands alone, and a second result does not take the place of the first.
  expect(insertStep("agent", nodes, edges).edges).toEqual(edges);
  expect(insertStep("output", nodes, edges, chosen).edges).toHaveLength(edges.length + 1);
});
