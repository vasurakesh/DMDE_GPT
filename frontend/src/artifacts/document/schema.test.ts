import { Editor } from "@tiptap/core";
import { expect, test } from "vitest";

import { accepted, suggestionsIn } from "./model";
import { extensions } from "./schema";

const open = (text: string) =>
  new Editor({
    element: document.createElement("div"),
    extensions: extensions("a"),
    content: { type: "doc", content: [{ type: "paragraph", content: [{ type: "text", text }] }] },
  });

test("a tracked change is accepted or rejected as a whole", () => {
  const editor = open("The old pump");
  editor.commands.toggleTracking();
  editor.chain().setTextSelection({ from: 5, to: 8 }).insertContent("new").run();
  const found = suggestionsIn(editor.state.doc);
  expect(found.map(({ kind, text }) => [kind, text])).toEqual(expect.arrayContaining([["deletion", "old"], ["insertion", "new"]]));
  expect(JSON.stringify(accepted(editor.getJSON()))).not.toContain("old");

  for (const id of new Set(found.map((one) => one.id))) editor.commands.acceptChange(id);
  expect(editor.getText()).toBe("The new pump");
  expect(suggestionsIn(editor.state.doc)).toEqual([]);
  editor.destroy();
});

test("a rejected change leaves the text as it was", () => {
  const editor = open("The old pump");
  editor.commands.toggleTracking();
  editor.chain().setTextSelection({ from: 5, to: 8 }).insertContent("new").run();
  for (const { id } of suggestionsIn(editor.state.doc)) editor.commands.rejectChange(id);
  expect(editor.getText()).toBe("The old pump");
  editor.destroy();
});
