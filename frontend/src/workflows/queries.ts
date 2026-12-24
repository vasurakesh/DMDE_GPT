import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type Workflow = Schema["Workflow"];

export const useWorkflows = (project: string | undefined, page: number) =>
  useQuery({
    queryKey: ["workflows", "list", project ?? null, page],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), ...(project && { project }) });
      return api<Schema["PaginatedWorkflowBriefList"]>(`workflows?${params}`);
    },
    placeholderData: keepPreviousData,
  });

export const useWorkflow = (id: string) =>
  useQuery({
    queryKey: ["workflows", "one", id],
    queryFn: () => api<Workflow>(`workflows/${id}`),
    // The editor starts from this once, so it must be fresh and must not change below it.
    staleTime: Infinity,
    gcTime: 0,
  });

export function useChangeWorkflow() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, method, body }: { id?: string; method: string; body?: unknown }) =>
      api<Workflow>(`workflows${id ? `/${id}` : ""}`, method, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["workflows", "list"] }),
  });
}
