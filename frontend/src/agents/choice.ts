import { useState } from "react";
import { useLocation } from "react-router";

import { useCan } from "@/auth/session";
import { type SkillBrief, useSkills } from "@/skills/queries";

/** Passed on by other pages, to start a chat with an agent or a skill. */
export interface AgentState {
  agent?: string | null;
  skill?: Pick<SkillBrief, "id" | "name" | "inputs">;
}

/** Whether an agent works on the next message, which one, and with which skill. */
export function useAgentChoice(initiallyOn: boolean) {
  const state = useLocation().state as AgentState | null;
  const can = useCan();
  const [isOn, setOn] = useState(initiallyOn || !!state?.skill);
  // Without a name the model chooses the agent that fits.
  const [agent, setAgent] = useState<string | null>(state?.agent ?? null);
  const [skill, setSkill] = useState<AgentState["skill"] | null>(state?.skill ?? null);
  const skills = useSkills().data;
  return {
    skills: skills ?? [],
    allowed: can("agents.use"),
    canUseSkills: can("skills.use") && can("agents.use"),
    isOn: isOn && can("agents.use"),
    agent,
    skill,
    turnOff: () => {
      setOn(false);
      setSkill(null);
    },
    choose: (id: string | null) => {
      setOn(true);
      setAgent(id);
    },
    use: (chosen: NonNullable<AgentState["skill"]>) => {
      setOn(true);
      setSkill(chosen);
    },
    dropSkill: () => setSkill(null),
  };
}

export type AgentChoice = ReturnType<typeof useAgentChoice>;
