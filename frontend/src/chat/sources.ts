import { useState } from "react";
import { useLocation } from "react-router";

import { errorText, type Schema } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan } from "@/auth/session";
import { type Document, isBusy, useDocumentList, useLibraries } from "@/knowledge/queries";

export type AnswerMode = Schema["AnswerModeEnum"];

/** Two empty lists mean everything that the person can read. */
export interface Sources {
  libraries: string[];
  documents: string[];
}

/** Passed on by the Knowledge pages, to start a chat about something. */
export interface AskAbout {
  sources: Sources;
  mode: AnswerMode;
}

export const MAX_COMPARED = 5;

export const isEverything = (sources: Sources) => !sources.libraries.length && !sources.documents.length;

/** The server leaves nothing out, but its description says that both lists may be missing. */
export function toSources(value: Schema["Sources"] | null | undefined): Sources | null {
  return value ? { libraries: value.libraries ?? [], documents: value.documents ?? [] } : null;
}

export interface Chip {
  id: string;
  kind: "library" | "document";
  name: string;
  state: "ready" | "busy" | "failed";
  note?: string;
}

/** Names and states of the chosen sources. */
export function useSourceChips(sources: Sources | null): Chip[] {
  const libraries = useLibraries();
  const documents = useDocumentList(sources?.documents ?? []);
  if (!sources) return [];
  return [
    ...sources.libraries.map((id): Chip => {
      const library = libraries.data?.find((l) => l.id === id);
      const gone = libraries.data && !library;
      return { id, kind: "library", name: library?.name ?? (gone ? "No longer available" : "…"), state: gone ? "failed" : "ready" };
    }),
    ...sources.documents.map((id, index): Chip => {
      const query = documents[index];
      if (query?.error) return { id, kind: "document", name: "No longer available", state: "failed" };
      if (!query?.data) return { id, kind: "document", name: "…", state: "busy" };
      const { title, latest, current_version } = query.data;
      if (current_version) return { id, kind: "document", name: title, state: "ready" };
      if (isBusy(latest)) {
        const waiting = latest.job.status === "queued";
        return { id, kind: "document", name: title, state: "busy", note: waiting ? "Waiting" : latest.job.step_name };
      }
      return { id, kind: "document", name: title, state: "failed", note: latest.job.error };
    }),
  ];
}

export function useSourceChoice(initial?: Sources | null, initialMode?: AnswerMode) {
  const state = useLocation().state as Partial<AskAbout> | null;
  const can = useCan();
  const [value, setValue] = useState<Sources | null>(state?.sources ?? initial ?? null);
  const [mode, setMode] = useState<AnswerMode>(state?.mode ?? initialMode ?? "ask");
  const [sending, setSending] = useState<{ name: string; percent: number } | null>(null);
  const [error, setError] = useState("");
  const chips = useSourceChips(value);

  const canCompare = !!value && !value.libraries.length && value.documents.length > 1 && value.documents.length <= MAX_COMPARED;
  const attach = async (files: File[]) => {
    setError("");
    for (const file of files) {
      setSending({ name: file.name, percent: 0 });
      try {
        const made = await upload<Document>("knowledge/my-files", file, (percent) =>
          setSending({ name: file.name, percent }),
        );
        setValue((old) => ({ libraries: old?.libraries ?? [], documents: [...(old?.documents ?? []), made.id] }));
      } catch (problem) {
        setError(`${file.name}: ${errorText(problem)}`);
      }
    }
    setSending(null);
  };
  const remove = (id: string) =>
    setValue((old) => {
      if (!old) return null;
      const left = { libraries: old.libraries.filter((l) => l !== id), documents: old.documents.filter((d) => d !== id) };
      // Taking away the last source must not turn into searching everything.
      return isEverything(left) ? null : left;
    });
  return {
    value,
    set: setValue,
    remove,
    attach,
    sending,
    error,
    chips,
    canCompare,
    mode: canCompare ? mode : ("ask" as const),
    setMode,
    allowed: can("knowledge.read"),
    canAttach: can("knowledge.use"),
    isReady: !sending && chips.every((chip) => chip.state === "ready"),
  };
}

export type SourceChoice = ReturnType<typeof useSourceChoice>;
