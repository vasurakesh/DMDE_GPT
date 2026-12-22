import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type Model = Schema["RegisteredModel"];
export type Provider = Schema["Provider"];
export type RegistryStatus = Schema["RegistryStatus"];

export const useProviders = () =>
  useQuery({ queryKey: ["admin-providers"], queryFn: () => api<Provider[]>("admin/providers") });

export const useModels = () => useQuery({ queryKey: ["admin-models"], queryFn: () => api<Model[]>("admin/models") });

export const useRegistryStatus = () =>
  useQuery({
    queryKey: ["admin-model-status"],
    queryFn: () => api<RegistryStatus>("admin/models/status"),
    refetchInterval: 5_000,
  });

interface Change {
  path: string;
  method: "POST" | "PATCH" | "DELETE";
  body?: unknown;
}

export function useChangeRegistry() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method, body }: Change) => api(`admin/${path}`, method, body),
    onSuccess: () =>
      Promise.all(
        ["admin-providers", "admin-models", "admin-model-status", "models"].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  });
}
