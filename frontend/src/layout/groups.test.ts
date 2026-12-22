import type { Conversation } from "@/chat/queries";

import { groupByAge } from "./groups";

test("chats are grouped by day, pinned ones first", () => {
  const now = new Date(2026, 11, 22, 9);
  const chat = (id: string, day: number, is_pinned = false) =>
    ({ id, is_pinned, last_message_at: new Date(2026, 11, day, 23).toISOString() }) as Conversation;
  const groups = groupByAge([chat("p", 1, true), chat("a", 21), chat("b", 18), chat("c", 2)], now);
  expect(groups.map(([label, chats]) => [label, chats.map((c) => c.id)])).toEqual([
    ["Pinned", ["p"]],
    ["Yesterday", ["a"]],
    ["Last 7 days", ["b"]],
    ["Last 30 days", ["c"]],
  ]);
});
