import { useState } from "react";
import { useLocation } from "react-router";

import { useMe } from "@/auth/session";

import { type AvailableModel, type ReasoningChoice, useAvailableModels } from "./queries";

/** The model and reasoning level for the next answer. */
/** Carries the choice made on the new chat page over to the conversation it starts. */
export interface ChatLocationState {
  level?: ReasoningChoice;
}

export function useAnswerOptions(lastModelId?: string | null) {
  const { preferences } = useMe();
  const state = useLocation().state as ChatLocationState | null;
  const query = useAvailableModels();
  const [chosen, setModel] = useState<string | null>(null);
  const [level, setLevel] = useState<ReasoningChoice>(state?.level ?? preferences.reasoning_level);
  const models: AvailableModel[] = query.data ?? [];
  const model =
    [chosen, lastModelId, preferences.default_model].map((id) => models.find((m) => m.id === id)).find(Boolean) ??
    models.find((m) => m.is_default) ??
    models[0];
  return { query, models, model, level, setModel, setLevel };
}
