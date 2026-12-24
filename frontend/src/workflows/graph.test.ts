import { canConnect, EMPTY_GRAPH, newEdge, newStep, type Step, stepsBefore, toEdges, toGraph } from "./graph";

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
