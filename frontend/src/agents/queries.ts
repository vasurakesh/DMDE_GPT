import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";
import { useCan } from "@/auth/session";

export type Run = Schema["Run"];
export type RunBrief = Schema["RunBrief"];
export type RunStep = Schema["Step"];
export type Approval = Schema["Approval"];
export type Agent = Schema["Agent"];

export const isWorking = (run: { status: RunBrief["status"] }) => ["queued", "running", "waiting"].includes(run.status);

export const useAgents = () => {
  const allowed = useCan()("agents.use");
  return useQuery({ queryKey: ["agents"], queryFn: () => api<Agent[]>("agents"), staleTime: 60_000, enabled: allowed });
};

/** One run. It is asked for again as long as it works, and more slowly while it waits for the person. */
export const useRun = (id: string, enabled = true) =>
  useQuery({
    queryKey: ["runs", "one", id],
    queryFn: () => api<Run>(`runs/${id}`),
    enabled,
    refetchInterval: ({ state }) => {
      if (!state.data || !isWorking(state.data)) return false;
      return state.data.status === "waiting" ? 5000 : 1500;
    },
  });

export interface RunFilter {
  kind?: string;
  project?: string;
  workflow?: string;
}

export const useRuns = (filter: RunFilter, page: number) =>
  useQuery({
    queryKey: ["runs", "list", filter, page],
    queryFn: () => {
      const given = Object.entries(filter).filter(([, value]) => value);
      return api<Schema["PaginatedRunBriefList"]>(`runs?${new URLSearchParams([...given, ["page", String(page)]])}`);
    },
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) => (state.data?.results.some(isWorking) ? 4000 : false),
  });

export const useApprovals = () => {
  const allowed = useCan()("agents.use");
  return useQuery({
    queryKey: ["approvals"],
    queryFn: () => api<Approval[]>("approvals"),
    refetchInterval: 20_000,
    enabled: allowed,
  });
};

/** Anything that changes a run answers with the run, or with nothing. */
export function useChangeRun<T = Run>() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method = "POST", body }: { path: string; method?: string; body?: unknown }) => api<T>(path, method, body),
    onSettled: () => {
      client.invalidateQueries({ queryKey: ["runs"] });
      client.invalidateQueries({ queryKey: ["approvals"] });
    },
  });
}
