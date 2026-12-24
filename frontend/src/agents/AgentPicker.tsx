import { Bot, Sparkles, X } from "lucide-react";
import { useEffect, useState } from "react";

import { type SkillBrief, useSuggestions } from "@/skills/queries";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Menu, MenuChoices } from "@/ui/Menu";

import type { AgentChoice } from "./choice";
import { useAgents } from "./queries";

const OFF = "off";
const ANY = "any";

/** Turns the agent on, and says which one. */
export function AgentPicker({ choice, className }: { choice: AgentChoice; className: string }) {
  const agents = useAgents().data ?? [];
  const chosen = agents.find((agent) => agent.id === choice.agent);
  return (
    <Menu
      align="start"
      side="top"
      className="w-80"
      trigger={
        <Button variant="ghost" aria-label={choice.isOn ? `Agent: ${chosen?.name ?? "chosen for you"}` : "Agent"} className={cn(className, choice.isOn && "bg-accent-soft text-ink")}>
          <Bot className="size-4" aria-hidden />
          <span className="max-sm:sr-only">{(choice.isOn && chosen?.name) || "Agent"}</span>
        </Button>
      }
    >
      <MenuChoices
        label="Who answers"
        value={choice.isOn ? (chosen?.id ?? ANY) : OFF}
        onChange={(value) => (value === OFF ? choice.turnOff() : choice.choose(value === ANY ? null : value))}
        choices={[
          { value: OFF, label: "Only the model", description: "Answers at once, without tools" },
          { value: ANY, label: "An agent that fits", description: "Searches, calculates and writes for you, step by step" },
          ...agents.map((agent) => ({ value: agent.id, label: agent.name, description: agent.description })),
        ]}
      />
    </Menu>
  );
}

const matching = (skills: SkillBrief[], typed: string) => {
  const word = typed.toLowerCase();
  const usable = skills.filter((skill) => skill.is_usable);
  const first = usable.filter((skill) => skill.name.startsWith(word));
  return [...first, ...usable.filter((skill) => !first.includes(skill) && skill.name.includes(word))].slice(0, 8);
};

/** Skills by their name, while the message is only “/” and a word. */
export function useSkillCommands(choice: AgentChoice | undefined, text: string, clear: () => void) {
  const [at, setAt] = useState(0);
  const [closed, setClosed] = useState(false);
  const typed = choice?.canUseSkills ? /^\/([\w-]*)$/.exec(text)?.[1] : undefined;
  const found = typed === undefined || closed ? [] : matching(choice!.skills, typed);
  useEffect(() => setAt(0), [typed]);
  useEffect(() => setClosed(false), [typed === undefined]);
  const pick = (skill: SkillBrief) => {
    choice!.use(skill);
    clear();
  };
  return {
    found,
    at,
    pick,
    /** True when the key was meant for the list. */
    onKey: (key: string): boolean => {
      if (found.length === 0) return false;
      if (key === "ArrowDown") setAt((at + 1) % found.length);
      else if (key === "ArrowUp") setAt((at + found.length - 1) % found.length);
      else if (key === "Enter" || key === "Tab") pick(found[at]!);
      else if (key === "Escape") setClosed(true);
      else return false;
      return true;
    },
  };
}

export type SkillCommands = ReturnType<typeof useSkillCommands>;

export function SkillCommandList({ commands, id }: { commands: SkillCommands; id: string }) {
  if (commands.found.length === 0) return null;
  return (
    <ul id={id} role="listbox" aria-label="Skills" className="mb-1 max-h-72 overflow-y-auto border-b pb-1">
      {commands.found.map((skill, index) => (
        <li
          key={skill.id}
          id={`${id}-${index}`}
          role="option"
          aria-selected={index === commands.at}
          className={cn("hover:bg-hover cursor-pointer rounded-lg px-2.5 py-1.5", index === commands.at && "bg-hover")}
          onMouseDown={(event) => {
            event.preventDefault();
            commands.pick(skill);
          }}
        >
          <span className="font-medium">/{skill.name}</span>
          <span className="text-muted line-clamp-1 text-[13px]">{skill.description}</span>
        </li>
      ))}
    </ul>
  );
}

/** The skill of the next message, or one that would fit what is typed. */
export function SkillBar({ choice, text }: { choice: AgentChoice; text: string }) {
  const [settled, setSettled] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text.trim()), 700);
    return () => clearTimeout(timer);
  }, [text]);
  const { skill } = choice;
  const wanted = choice.canUseSkills && !skill && !settled.startsWith("/");
  const suggested = useSuggestions(settled, wanted);
  if (skill) {
    return (
      <div className="flex flex-wrap items-center gap-2 px-1 pt-1 text-[13px]">
        <span className="bg-accent-soft inline-flex items-center gap-1.5 rounded-lg py-1 pr-1 pl-2 font-medium">
          <Sparkles className="text-accent size-3.5" aria-hidden />/{skill.name}
          <button type="button" aria-label={`Remove ${skill.name}`} className="hover:bg-line rounded p-0.5" onClick={choice.dropSkill}>
            <X className="size-3.5" aria-hidden />
          </button>
        </span>
        {skill.inputs && <span className="text-muted">Give it: {skill.inputs}</span>}
      </div>
    );
  }
  const found = wanted && text.trim() ? (suggested.data ?? []).slice(0, 2) : [];
  if (found.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5 px-1 pt-1 text-[13px]">
      <span className="text-muted">Fits this:</span>
      {found.map((one) => (
        <button
          key={one.id}
          type="button"
          title={one.description}
          className="hover:bg-hover inline-flex items-center gap-1.5 rounded-lg border px-2 py-0.5"
          onClick={() => choice.use(one)}
        >
          <Sparkles className="text-accent size-3.5" aria-hidden />/{one.name}
        </button>
      ))}
    </div>
  );
}
