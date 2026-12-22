import { expect, test } from "vitest";

import { type Diagram, draw } from "./diagram";

const node = (id: string, group = "") => ({ id, label: id, shape: "box", group });
const flow = (nodes: Diagram["nodes"]): Diagram => ({ style: "flowchart", nodes, links: [{ source: "a", target: "b", label: "" }] });

test("parts are linked and do not overlap", () => {
  const made = draw(flow([node("a"), node("b")]));
  const boxes = made.filter((one) => one.type === "rectangle");
  const [arrow] = made.filter((one) => one.type === "arrow");
  expect(boxes).toHaveLength(2);
  expect(boxes[0]!.y! + boxes[0]!.height!).toBeLessThan(boxes[1]!.y!);
  expect(arrow).toMatchObject({ start: { id: boxes[0]!.id }, end: { id: boxes[1]!.id } });
});

test("a frame is drawn only around groups that say something", () => {
  const frames = (nodes: Diagram["nodes"]) => draw(flow(nodes)).filter((one) => "strokeStyle" in one && one.strokeStyle === "dashed").length;
  expect(frames([node("a", "One"), node("b", "Two")])).toBe(0);
  expect(frames([node("a", "One"), node("b", "One")])).toBe(1);
});
