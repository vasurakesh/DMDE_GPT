import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Tooltip } from "radix-ui";

import { Composer } from "@/chat/Composer";
import type { SkillBrief } from "@/skills/queries";

import type { AgentChoice } from "./choice";

const skill = (name: string, is_usable = true) => ({ id: name, name, description: `About ${name}`, is_usable }) as SkillBrief;

function show(change: Partial<AgentChoice> = {}) {
  const choice: AgentChoice = {
    skills: [skill("meeting-minutes"), skill("letter"), skill("minutes-old", false)],
    allowed: true,
    canUseSkills: true,
    isOn: false,
    agent: null,
    skill: null,
    turnOff: vi.fn(),
    choose: vi.fn(),
    use: vi.fn(),
    dropSkill: vi.fn(),
    ...change,
  };
  const onSend = vi.fn(() => Promise.resolve());
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  const client = new QueryClient();
  client.setQueryData(["session"], { user: { permissions: ["agents.use", "skills.use"] } });
  render(
    <QueryClientProvider client={client}>
      <Tooltip.Provider>
        <Composer
          models={[]}
          model={{ id: "m", display_name: "Tiny", is_default: true, is_available: true, supports_reasoning: false }}
          level="auto"
          busy={false}
          answering={false}
          agent={choice}
          onModel={vi.fn()}
          onLevel={vi.fn()}
          onSend={onSend}
          onStop={vi.fn()}
        />
      </Tooltip.Provider>
    </QueryClientProvider>,
  );
  return { choice, onSend, box: screen.getByRole("textbox", { name: "Message" }) };
}

test("a slash offers the skills that can be used, and Enter takes one", async () => {
  const { choice, onSend, box } = show();
  await userEvent.type(box, "/m");
  expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["/meeting-minutesAbout meeting-minutes"]);
  await userEvent.type(box, "{Enter}");
  expect(choice.use).toHaveBeenCalledWith(expect.objectContaining({ name: "meeting-minutes" }));
  expect(onSend).not.toHaveBeenCalled();
  expect(box).toHaveValue("");
});

test("Escape closes the list and a slash inside a sentence is only a slash", async () => {
  const { onSend, box } = show();
  await userEvent.type(box, "/{Escape}");
  expect(screen.queryByRole("option")).toBeNull();
  await userEvent.clear(box);
  await userEvent.type(box, "and/or{Enter}");
  expect(screen.queryByRole("option")).toBeNull();
  expect(onSend).toHaveBeenCalledWith("and/or");
});

test("without the right to use skills there is no list", async () => {
  const { box } = show({ canUseSkills: false });
  await userEvent.type(box, "/");
  expect(screen.queryByRole("option")).toBeNull();
});
