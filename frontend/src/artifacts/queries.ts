import { keepPreviousData, type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError, errorText, type Schema } from "@/api/client";
import type { Sources } from "@/chat/sources";

export type Kind = Schema["ArtifactKindEnum"];
export type ArtifactBrief = Schema["ArtifactBrief"];
export type Artifact = Omit<Schema["Artifact"], "content"> & { content: unknown };
export type Version = Schema["ArtifactVersion"];
export type Comment = Schema["Comment"];
export type Job = Omit<Schema["StudioJob"], "result"> & { result: Record<string, unknown> | null };
export type GenerateOptions = Schema["GenerateOptionsRequest"];

export interface ListFilter {
  kinds?: Kind[];
  project?: string | null;
  search?: string;
  page?: number;
}

export function useArtifacts({ kinds = [], project, search = "", page = 1 }: ListFilter) {
  const params = new URLSearchParams({ search, page: String(page) });
  if (kinds.length) params.set("kind", kinds.join(","));
  if (project) params.set("project", project);
  return useQuery({
    queryKey: ["artifacts", "list", params.toString()],
    queryFn: () => api<Schema["PaginatedArtifactBriefList"]>(`artifacts?${params}`),
    placeholderData: keepPreviousData,
  });
}

/** The editor holds the newest state itself, so what was loaded once is not loaded again under it. */
export const useArtifact = (id: string) =>
  useQuery({
    queryKey: ["artifacts", "one", id],
    queryFn: () => api<Artifact>(`artifacts/${id}`),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

export const useVersions = (id: string) =>
  useQuery({ queryKey: ["artifacts", "versions", id], queryFn: () => api<Version[]>(`artifacts/${id}/versions`) });

export const loadVersion = (id: string, number: number) =>
  api<Version & { content: unknown }>(`artifacts/${id}/versions/${number}`);

export const useComments = (id: string) =>
  useQuery({ queryKey: ["artifacts", "comments", id], queryFn: () => api<Comment[]>(`artifacts/${id}/comments`) });

function refreshLists(client: QueryClient) {
  void client.invalidateQueries({ queryKey: ["artifacts", "list"] });
  void client.invalidateQueries({ queryKey: ["artifacts", "versions"] });
  void client.invalidateQueries({ queryKey: ["learning"] });
  void client.invalidateQueries({ queryKey: ["projects"] }); // The project's history has a new line.
}

export function useRefreshArtifacts() {
  const client = useQueryClient();
  return useCallback(() => refreshLists(client), [client]);
}

interface Change {
  path: string;
  method: "POST" | "PATCH" | "DELETE";
  body?: unknown;
}

/** Any change apart from saving the content. */
export function useChangeArtifact<T = Artifact>() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method, body }: Change) => api<T>(path, method, body),
    onSuccess: () => refreshLists(client),
  });
}

export function useChangeComment(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path = "", method, body }: Partial<Change> & Pick<Change, "method">) =>
      api<Comment>(`artifacts/${id}/comments${path}`, method, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["artifacts", "comments", id] }),
  });
}

// --- saving

export type SaveState = "saved" | "changed" | "saving" | "failed" | "conflict";
const SAVE_AFTER = 1200;
const RETRY_AFTER = 5000;

export interface Saving {
  state: SaveState;
  error: string;
  revision: () => number;
  /** What could not be saved because of a conflict. */
  unsaved: () => unknown;
  /** Tell it that something changed. The content is read only when it is time to save. */
  change: (read: () => unknown) => void;
  /** Save what is waiting now. */
  flush: () => Promise<boolean>;
}

/** Saves a moment after the last change, one save at a time, and before the page goes away. */
export function useSaving(id: string, firstRevision: number): Saving {
  const client = useQueryClient();
  const [state, setState] = useState<SaveState>("saved");
  const [error, setError] = useState("");
  const revision = useRef(firstRevision);
  const waiting = useRef<(() => unknown) | null>(null);
  const lost = useRef<(() => unknown) | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const running = useRef<Promise<boolean> | null>(null);
  const stopped = useRef(false);

  const flush = useCallback(async (): Promise<boolean> => {
    clearTimeout(timer.current);
    if (running.current) await running.current;
    if (stopped.current) return false;
    const read = waiting.current;
    if (!read) return true;
    waiting.current = null;
    setState("saving");
    const work = async () => {
      try {
        const saved = await api<Schema["Saved"]>(`artifacts/${id}/content`, "PUT", {
          content: read(),
          revision: revision.current,
        });
        revision.current = saved.revision;
        setError("");
        setState(waiting.current ? "changed" : "saved");
        refreshLists(client);
        return true;
      } catch (problem) {
        setError(errorText(problem));
        if (problem instanceof ApiError && problem.status === 409) {
          stopped.current = true;
          lost.current = waiting.current ?? read;
          waiting.current = null;
          setState("conflict");
          return false;
        }
        waiting.current ??= read;
        setState("failed");
        // Without a connection the work is kept here and tried again.
        if (!(problem instanceof ApiError) || problem.status === 0 || problem.status >= 500) {
          timer.current = setTimeout(() => void flush(), RETRY_AFTER);
        }
        return false;
      }
    };
    running.current = work();
    const done = await running.current;
    running.current = null;
    return done;
  }, [client, id]);

  const change = useCallback(
    (read: () => unknown) => {
      if (stopped.current) {
        lost.current = read;
        return;
      }
      waiting.current = read;
      setState((old) => (old === "saving" ? old : "changed"));
      clearTimeout(timer.current);
      timer.current = setTimeout(() => void flush(), SAVE_AFTER);
    },
    [flush],
  );

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (!waiting.current && !running.current) return;
      void flush();
      event.preventDefault();
    };
    addEventListener("beforeunload", warn);
    return () => {
      removeEventListener("beforeunload", warn);
      void flush();
    };
  }, [flush]);

  return {
    state,
    error,
    change,
    flush,
    revision: useCallback(() => revision.current, []),
    unsaved: useCallback(() => lost.current?.(), []),
  };
}

// --- work that takes a while

const isActive = (job: Job) => job.status === "queued" || job.status === "running";

/** Starts work on the server and follows it. Closing the page does not stop it. */
export function useJob(onDone: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const done = useRef(onDone);
  done.current = onDone;

  const id = job?.id;
  const active = !!job && isActive(job);
  useEffect(() => {
    if (!active) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const look = async () => {
      try {
        const now = await api<Job>(`studio/jobs/${id}`);
        if (stop) return;
        setJob(now);
        if (now.status === "done") return done.current(now);
        if (now.status === "failed") return setError(now.error || "This did not work. Try again.");
      } catch (problem) {
        if (stop) return;
        if (problem instanceof ApiError && problem.status >= 400 && problem.status < 500) {
          setJob(null);
          return setError(errorText(problem));
        }
      }
      timer = setTimeout(look, 900);
    };
    timer = setTimeout(look, 400);
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [id, active]);

  const start = useCallback(async (request: () => Promise<Job>) => {
    setError("");
    setJob(null);
    setStarting(true);
    try {
      setJob(await request());
    } catch (problem) {
      setError(errorText(problem));
    } finally {
      setStarting(false);
    }
  }, []);
  const cancel = useCallback(async () => {
    setJob(null);
    if (id) await api(`studio/jobs/${id}/cancel`, "POST").catch(() => undefined);
  }, [id]);
  return { job, error, busy: starting || active, start, cancel };
}

export interface Assistance {
  action: string;
  text?: string;
  instruction?: string;
  options?: Record<string, unknown>;
  sources?: Sources | null;
  model?: string | null;
}

export const askForHelp = (id: string, about: Assistance) => api<Job>(`artifacts/${id}/assist`, "POST", about);

/** Save a file that the browser made or fetched. */
export function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** The server names the file, so this link is enough. */
export function downloadFrom(path: string) {
  const link = Object.assign(document.createElement("a"), { href: path, download: "" });
  document.body.append(link);
  link.click();
  link.remove();
}

export const fileName = (title: string, extension: string) =>
  `${title.replace(/[^\p{L}\p{N} ._()-]/gu, "_").trim() || "file"}.${extension}`;

export const assetUrl = (artifact: string, asset: string) => `/api/artifacts/${artifact}/files/${asset}`;
