import { expect, test } from "vitest";

import { pictureToPdf } from "./pdf";

test("the table at the end points at every object", async () => {
  const jpeg = { arrayBuffer: async () => new Uint8Array([255, 216, 10, 13, 255, 217]).buffer } as Blob;
  const made = await pictureToPdf(jpeg, { width: 4, height: 2 }, 3, 2);
  const text = await new Promise<string>((done) => {
    const reader = new FileReader();
    reader.onload = () => done(reader.result as string);
    reader.readAsText(made, "latin1");
  });
  const table = Number(/startxref\n(\d+)/.exec(text)![1]);
  expect(text.slice(table, table + 4)).toBe("xref");
  const places = [...text.slice(table).matchAll(/^(\d{10}) 00000 n/gm)].map((one) => Number(one[1]));
  expect(places.map((place) => text.slice(place, place + 7))).toEqual(["1 0 obj", "2 0 obj", "3 0 obj", "4 0 obj", "5 0 obj"]);
});
