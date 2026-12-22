import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type Memory = Schema["Memory"];
export type MemoryKind = Schema["MemoryKindEnum"];
export type Note = Schema["Note"];

/** Whose memory it is: the person's own, that of a project, or that of everyone. */
export type MemoryPlace = { scope: "user" | "organization" } | { scope: "project"; project: string };

export const useMemories = (place: MemoryPlace) =>
  useQuery({
    queryKey: ["memories", place],
    queryFn: () => api<Memory[]>(`memories?${new URLSearchParams({ ...place })}`),
  });

export function useNotes(project: string | null, search: string, page: number) {
  const params = new URLSearchParams({ search, page: String(page) });
  if (project) params.set("project", project);
  return useQuery({
    queryKey: ["notes", "list", params.toString()],
    queryFn: () => api<Schema["PaginatedNoteBriefList"]>(`notes?${params}`),
    placeholderData: keepPreviousData,
  });
}

export const useNote = (id: string) =>
  useQuery({ queryKey: ["notes", "one", id], queryFn: () => api<Note>(`notes/${id}`) });

interface Change {
  path: string;
  method: "POST" | "PATCH" | "DELETE";
  body?: unknown;
}

function useChange<T>(key: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method, body }: Change) => api<T>(path, method, body),
    onSuccess: () =>
      void setTimeout(() => {
        client.invalidateQueries({ queryKey: [key] });
        client.invalidateQueries({ queryKey: ["projects"] }); // The project's history has a new line.
      }, 0),
  });
}

export const useChangeMemory = () => useChange<Memory>("memories");
export const useChangeNote = () => useChange<Note>("notes");

/** The switch moves at once, and moves back if the server refuses. */
export function useSwitchMemory(place: MemoryPlace) {
  const client = useQueryClient();
  const queryKey = ["memories", place];
  return useMutation({
    mutationFn: ({ id, is_enabled }: Pick<Memory, "id" | "is_enabled">) =>
      api<Memory>(`memories/${id}`, "PATCH", { is_enabled }),
    onMutate: async ({ id, is_enabled }) => {
      await client.cancelQueries({ queryKey });
      client.setQueryData<Memory[]>(queryKey, (memories) =>
        memories?.map((memory) => (memory.id === id ? { ...memory, is_enabled } : memory)),
      );
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["memories"] });
      void client.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}
