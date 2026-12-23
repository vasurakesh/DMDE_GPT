import { expect, it } from "vitest";

import { type Card, drawQuestions, type Question, queueOf } from "./queries";

const card = (id: string): Card => ({ id, front: id, back: id });
const seen = (id: string, due: string) => ({ card: id, due_at: due, interval_days: 1, repetitions: 1, lapses: 0 });

it("shows what is due before new cards, and leaves out what can wait", () => {
  const cards = ["new", "late", "later", "waits", "new 2", "new 3"].map(card);
  const progress = [seen("later", "2026-01-02T00:00:00Z"), seen("late", "2026-01-01T00:00:00Z"), seen("waits", "2026-02-01T00:00:00Z")];
  const queue = queueOf(cards, progress, Date.parse("2026-01-10T00:00:00Z"), 2);
  expect(queue.map((one) => one.id)).toEqual(["late", "later", "new", "new 2"]);
});

it("draws some questions of one level without changing the quiz", () => {
  const questions = ["easy", "hard", "hard", "hard"].map((difficulty, n) => ({ id: String(n), difficulty }) as Question);
  const drawn = drawQuestions(questions, "hard", 2, () => 0);
  expect(drawn).toHaveLength(2);
  expect(new Set(drawn.map((one) => one.id)).size).toBe(2);
  expect(drawn.every((one) => one.difficulty === "hard")).toBe(true);
  expect(questions.map((one) => one.id)).toEqual(["0", "1", "2", "3"]);
});
