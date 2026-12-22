import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Tooltip } from "radix-ui";
import type { ComponentProps } from "react";

import { Composer } from "./Composer";
import type { AvailableModel } from "./queries";

const model: AvailableModel = {
  id: "m",
  display_name: "Tiny",
  is_default: true,
  is_available: true,
  supports_reasoning: true,
};

function show(props: Partial<ComponentProps<typeof Composer>> = {}) {
  const onSend = vi.fn(() => Promise.resolve());
  const onStop = vi.fn();
  render(
    <Tooltip.Provider>
      <Composer
        models={[model]}
        model={model}
        level="auto"
        busy={false}
        answering={false}
        onModel={vi.fn()}
        onLevel={vi.fn()}
        onSend={onSend}
        onStop={onStop}
        {...props}
      />
    </Tooltip.Provider>,
  );
  return { onSend, onStop, box: screen.getByRole("textbox", { name: "Message" }) };
}

test("Enter sends and Shift+Enter starts a line", async () => {
  const { onSend, box } = show();
  await userEvent.type(box, "one{Shift>}{Enter}{/Shift}two{Enter}");
  expect(onSend).toHaveBeenCalledWith("one\ntwo");
  await waitFor(() => expect(box).toHaveValue(""));
});

test("Enter that confirms a word in an input method does not send", () => {
  const { onSend, box } = show();
  fireEvent.change(box, { target: { value: "にほん" } });
  fireEvent.keyDown(box, { key: "Enter", isComposing: true });
  expect(onSend).not.toHaveBeenCalled();
});

test("a message that could not be sent stays in the box", async () => {
  const onSend = vi.fn(() => Promise.reject(new Error("offline")));
  const { box } = show({ onSend });
  await userEvent.type(box, "keep me{Enter}");
  expect(onSend).toHaveBeenCalled();
  expect(box).toHaveValue("keep me");
});

test("while an answer is written there is a stop button instead", async () => {
  const { onSend, onStop, box } = show({ answering: true });
  await userEvent.type(box, "next{Enter}");
  expect(onSend).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(onStop).toHaveBeenCalled();
});
