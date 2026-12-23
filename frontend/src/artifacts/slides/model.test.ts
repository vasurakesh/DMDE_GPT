import { expect, test } from "vitest";

import { type Box, colorOf, fromLayout, move, relayout, snap, type Theme } from "./model";

const title: Box = { type: "text", role: "title", slot: "title", x: 0, y: 0, w: 100, h: 40 };
const body: Box = { type: "text", role: "body", slot: "body", x: 0, y: 50, w: 100, h: 90 };
const picture: Box = { type: "image", slot: "image", x: 200, y: 50, w: 90, h: 90 };

test("another layout keeps what is on the slide", () => {
  const slide = fromLayout({ id: "content", boxes: [title, body] });
  slide.elements[0]!.text = "Pumps";
  slide.elements[1]!.text = "They are old";
  const next = relayout(slide, { id: "picture", boxes: [{ ...title, x: 10 }, picture] });
  expect(next.elements.map((one) => [one.type, one.text, one.x])).toEqual([
    ["text", "Pumps", 10],
    ["image", undefined, 200],
    ["text", "They are old", 0],
  ]);
});

test("slides change places", () => {
  expect(move(["a", "b", "c"], 0, 2)).toEqual(["b", "c", "a"]);
});

test("a box lines up with the middle of the slide when it is near", () => {
  const near = snap({ x: 537, y: 200, w: 200, h: 50 }, []);
  expect([near.x, near.guides.x]).toEqual([540, 640]);
  const far = snap({ x: 500, y: 200, w: 200, h: 50 }, []);
  expect([far.x, far.guides.x]).toEqual([500, undefined]);
});

test("a colour is a name of the theme or a value", () => {
  const theme = { accent: "#123456", text: "#000000" } as Theme;
  expect([colorOf(theme, "accent", "text"), colorOf(theme, "#ff0000", "text"), colorOf(theme, null, "text")]).toEqual(["#123456", "#ff0000", "#000000"]);
});
