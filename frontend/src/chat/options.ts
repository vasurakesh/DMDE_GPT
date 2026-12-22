import { useState } from "react";

import { useMe } from "@/auth/session";

import { type AvailableModel, type ReasoningChoice, useAvailableModels } from "./queries";

/** The model and reasoning level for the next answer. */
export function useAnswerOptions(lastModelId?: string | null) {
  const { preferences } = useMe();
  const query = useAvailableModels();
  const [chosen, setModel] = useState<string | null>(null);
  const [level, setLevel] = useState<ReasoningChoice>(preferences.reasoning_level ?? "auto");
  const models: AvailableModel[] = query.data ?? [];
  const model =
    [chosen, lastModelId, preferences.default_model].map((id) => models.find((m) => m.id === id)).find(Boolean) ??
    models.find((m) => m.is_default) ??
    models[0];
  return { query, models, model, level, setModel, setLevel };
}
