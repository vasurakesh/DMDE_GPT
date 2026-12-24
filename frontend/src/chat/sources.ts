import { useState } from "react";
import { useLocation } from "react-router";

import { errorText, type Schema } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan } from "@/auth/session";
import { type Document, isBusy, useDocumentList, useLibraries } from "@/knowledge/queries";
import { useProjectList } from "@/projects/queries";

export type AnswerMode = Schema["AnswerModeEnum"];

/**
 * Without any choice it means everything that the person can read, and in a project everything
 * that belongs to the project.
 */
export interface Sources {
  libraries: string[];
  documents: string[];
  projects: string[];
}

export const EVERYTHING: Sources = { libraries: [], documents: [], projects: [] };

/** Passed on by the Knowledge pages, to start a chat about something. */
export interface AskAbout {
  sources: Sources;
  mode: AnswerMode;
}

export const MAX_COMPARED = 5;

export const isEverything = (sources: Sources) => !sources.libraries.length && !sources.documents.length && !sources.projects.length;

/** The server leaves nothing out, but its description says that the lists may be missing. */
export function toSources(value: Schema["Sources"] | null | undefined): Sources | null {
  return value ? { ...EVERYTHING, ...value } : null;
}

export interface Chip {
  id: string;
  kind: "library" | "document" | "project";
  name: string;
  state: "ready" | "busy" | "failed";
  note?: string;
}

/** Names and states of the chosen sources. */
export function useSourceChips(sources: Sources | null): Chip[] {
  const libraries = useLibraries();
  const projects = useProjectNames(sources?.projects ?? []);
  const documents = useDocumentList(sources?.documents ?? []);
  if (!sources) return [];
  return [
    ...projects,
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

function useProjectNames(ids: string[]): Chip[] {
  return useProjectList(ids).map(({ data, error }, index) => ({
    id: ids[index]!,
    kind: "project",
    name: data?.name ?? (error ? "No longer available" : "…"),
    state: error ? "failed" : "ready",
  }));
}

/** `project` is the one that the conversation belongs to. Its sources are all that can be chosen. */
export function useSourceChoice(initial?: Sources | null, initialMode?: AnswerMode, project?: string | null) {
  const state = useLocation().state as Partial<AskAbout> | null;
  const can = useCan();
  const [value, setValue] = useState<Sources | null>(state?.sources ?? initial ?? null);
  const [mode, setMode] = useState<AnswerMode>(() => {
    const first = state?.mode ?? initialMode ?? "ask";
    return first === "agent" ? "ask" : first; // An agent is chosen separately.
  });
  const [sending, setSending] = useState<{ name: string; percent: number } | null>(null);
  const [error, setError] = useState("");
  const chips = useSourceChips(value);

  const canCompare = !!value && !value.libraries.length && !value.projects.length && value.documents.length > 1 && value.documents.length <= MAX_COMPARED;
  const attach = async (files: File[]) => {
    setError("");
    for (const file of files) {
      setSending({ name: file.name, percent: 0 });
      try {
        const made = await upload<Document>("knowledge/my-files", file, (percent) =>
          setSending({ name: file.name, percent }),
        );
        setValue((old) => ({ ...EVERYTHING, ...old, documents: [...(old?.documents ?? []), made.id] }));
      } catch (problem) {
        setError(`${file.name}: ${errorText(problem)}`);
      }
    }
    setSending(null);
  };
  const remove = (id: string) =>
    setValue((old) => {
      if (!old) return null;
      const without = (ids: string[]) => ids.filter((other) => other !== id);
      const left = {
        libraries: without(old.libraries),
        documents: without(old.documents),
        projects: without(old.projects),
      };
      // Taking away the last source must not turn into searching everything.
      return isEverything(left) ? null : left;
    });
  return {
    project: project ?? null,
    value,
    set: setValue,
    remove,
    attach,
    sending,
    error,
    chips,
    canCompare,
    // Comparing needs several documents, and teaching goes with any sources or none.
    mode: mode === "compare" && !canCompare ? ("ask" as const) : mode,
    setMode,
    allowed: can("knowledge.read"),
    canAttach: can("knowledge.use"),
    isReady: !sending && chips.every((chip) => chip.state === "ready"),
  };
}

export type SourceChoice = ReturnType<typeof useSourceChoice>;
