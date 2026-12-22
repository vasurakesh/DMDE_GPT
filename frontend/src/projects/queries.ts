import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type Project = Schema["Project"];
export type ProjectDetail = Schema["ProjectDetail"];
export type Instruction = Schema["Instruction"];

const KEY = "projects";

export const useProjects = (search = "", page = 1, size = 30) =>
  useQuery({
    queryKey: [KEY, "list", search, page, size],
    queryFn: () =>
      api<Schema["PaginatedProjectList"]>(
        `projects?${new URLSearchParams({ search, page: String(page), page_size: String(size) })}`,
      ),
    placeholderData: keepPreviousData,
  });

const projectQuery = (id: string) => ({
  queryKey: [KEY, "one", id],
  queryFn: () => api<ProjectDetail>(`projects/${id}`),
});

export const useProject = (id: string | null | undefined) => useQuery({ ...projectQuery(id ?? ""), enabled: !!id });

export const useProjectList = (ids: string[]) => useQueries({ queries: ids.map(projectQuery) });

export const useMembers = (id: string) =>
  useQuery({ queryKey: [KEY, "members", id], queryFn: () => api<Schema["Access"]>(`projects/${id}/members`) });

export const useInstructions = (id: string, page: number) =>
  useQuery({
    queryKey: [KEY, "instructions", id, page],
    queryFn: () => api<Schema["PaginatedInstructionList"]>(`projects/${id}/instructions?page=${page}`),
    placeholderData: keepPreviousData,
  });

export const useActivity = (id: string, page: number) =>
  useQuery({
    queryKey: [KEY, "activity", id, page],
    queryFn: () => api<Schema["PaginatedActivityList"]>(`projects/${id}/activity?page=${page}`),
    placeholderData: keepPreviousData,
  });

interface Change {
  path?: string;
  method: "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
}

/** Any change of a project. Documents and chats show it too, so they are loaded again as well. */
export function useChangeProject<T = unknown>() {
  const client = useQueryClient();
  const refresh = () => {
    for (const key of [KEY, "knowledge", "conversations"]) client.invalidateQueries({ queryKey: [key] });
  };
  return useMutation({
    mutationFn: ({ path = "", method, body }: Change) => api<T>(`projects${path && `/${path}`}`, method, body),
    // A page of something that is gone closes first. Loading it again would only show an error.
    onSuccess: () => void setTimeout(refresh, 0),
  });
}
