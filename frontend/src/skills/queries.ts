import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";
import { useCan } from "@/auth/session";

export type SkillBrief = Schema["Skill"];
export type Skill = Schema["SkillDetail"];
export type SkillVersion = Schema["SkillVersionDetail"];
export type Category = SkillBrief["category"];

export const CATEGORIES: Record<Category, string> = {
  writing: "Writing",
  research: "Research",
  data: "Data",
  meetings: "Meetings and projects",
  media: "Video and media",
  development: "Software",
  other: "Other",
};

export const useSkills = (project?: string) => {
  const allowed = useCan()("skills.use");
  return useQuery({
    queryKey: ["skills", "list", project ?? null],
    queryFn: () => api<SkillBrief[]>(`skills${project ? `?project=${project}` : ""}`),
    enabled: allowed,
  });
};

export const useSkill = (id: string) =>
  useQuery({ queryKey: ["skills", "one", id], queryFn: () => api<Skill>(`skills/${id}`) });

/** The content of one file. `base` names whose copy it is: the person's, or the one under review. */
export const useSkillFile = (base: string, path: string | null) =>
  useQuery({
    queryKey: ["skills", "file", base, path],
    queryFn: () => api<Schema["FileContent"]>(`${base}/file?path=${encodeURIComponent(path!)}`),
    enabled: path !== null,
  });

export const useSuggestions = (text: string, enabled: boolean) =>
  useQuery({
    queryKey: ["skills", "suggest", text],
    queryFn: () => api<SkillBrief[]>("skills/suggest", "POST", { text }),
    enabled: enabled && text.length >= 15,
    staleTime: 60_000,
    retry: false,
  });

export const useTools = () =>
  useQuery({ queryKey: ["agent-tools"], queryFn: () => api<Schema["Tool"][]>("agents/tools"), staleTime: Infinity });

export function useChangeSkill<T = Skill>() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: string; body?: unknown }) => api<T>(path, method, body),
    onSuccess: () => void setTimeout(() => client.invalidateQueries({ queryKey: ["skills"] }), 0),
  });
}
