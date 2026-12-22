import { render, screen } from "@testing-library/react";
import { Tooltip } from "radix-ui";
import { MemoryRouter } from "react-router";

import { Known } from "./Known";
import type { Message } from "./tree";

const show = (known: Partial<Message>) =>
  render(
    <Tooltip.Provider>
      <MemoryRouter>
        <Known message={{ memories: [], instructions_version: null, ...known } as Message} project="p" />
      </MemoryRouter>
    </Tooltip.Provider>,
  );

test("an answer that was told nothing extra says nothing about it", () => {
  const { container } = show({});
  expect(container).toBeEmptyDOMElement();
});

test("an answer names what it was told, and shows the words", async () => {
  show({ memories: [{ id: "m", text: "Petra is the site manager.", scope: "project" }], instructions_version: 3 });
  const button = screen.getByRole("button", { name: "Used project instructions and 1 memory" });
  button.click();
  const dialog = await screen.findByRole("dialog");
  expect(dialog).toHaveTextContent("Petra is the site manager.");
  expect(dialog).toHaveTextContent("Version 3");
});
