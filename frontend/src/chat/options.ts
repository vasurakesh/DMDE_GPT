import { useState } from "react";
import { useLocation } from "react-router";

import type { AgentState } from "@/agents/choice";
import { useMe } from "@/auth/session";
import type { ProjectDetail } from "@/projects/queries";

import type { AnswerMode, Sources } from "./sources";
import { type AvailableModel, type ReasoningChoice, useAvailableModels } from "./queries";

/** Carries the choice made on the new chat page over to the conversation it starts. */
export interface ChatLocationState extends Pick<AgentState, "agent"> {
  level?: ReasoningChoice;
  sources?: Sources | null;
  mode?: AnswerMode;
}

/** The model and reasoning level for the next answer. A project's choice comes before the person's. */
export function useAnswerOptions(lastModelId?: string | null, project?: ProjectDetail) {
  const { preferences } = useMe();
  const state = useLocation().state as ChatLocationState | null;
  const query = useAvailableModels();
  const [chosen, setModel] = useState<string | null>(null);
  const [level, setLevel] = useState<ReasoningChoice>(state?.level ?? (project?.reasoning_level || preferences.reasoning_level));
  const models: AvailableModel[] = query.data ?? [];
  const model =
    [chosen, lastModelId, project?.default_model, preferences.default_model].map((id) => models.find((m) => m.id === id)).find(Boolean) ??
    models.find((m) => m.is_default) ??
    models[0];
  return { query, models, model, level, setModel, setLevel };
}
