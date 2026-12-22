import { currentBranch, type Message, newestLeaf } from "./tree";

const message = (id: string, parent: string | null) => ({ id, parent }) as Message;

// q1 has two answers. The first was followed up, and q1 itself was edited to q1b.
const messages = [
  message("q1", null),
  message("a1", "q1"),
  message("q2", "a1"),
  message("a2", "q2"),
  message("a1b", "q1"),
  message("q1b", null),
];
const ids = (list: Message[]) => list.map((m) => m.id);

test("the branch runs from the first message to the current one", () => {
  const steps = currentBranch(messages, "a2");
  expect(ids(steps.map((s) => s.message))).toEqual(["q1", "a1", "q2", "a2"]);
  expect(steps.map((s) => ids(s.versions))).toEqual([["q1", "q1b"], ["a1", "a1b"], ["q2"], ["a2"]]);
});

test("choosing a version goes to the end of its newest branch", () => {
  expect(newestLeaf(messages, "a1")).toBe("a2");
  expect(newestLeaf(messages, "q1")).toBe("a1b");
  expect(newestLeaf(messages, "q1b")).toBe("q1b");
});

test("an empty conversation has no steps", () => {
  expect(currentBranch([], null)).toEqual([]);
});
