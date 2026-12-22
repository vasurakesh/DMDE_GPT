import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type User = Schema["User"];

export const useRoles = () =>
  useQuery({ queryKey: ["roles"], queryFn: () => api<Schema["Role"][]>("admin/roles"), staleTime: Infinity });

export function useUsers(search: string, page: number) {
  return useQuery({
    queryKey: ["users", search, page],
    queryFn: () =>
      api<Schema["PaginatedUserList"]>(`admin/users?${new URLSearchParams({ search, page: String(page) })}`),
    placeholderData: keepPreviousData,
  });
}

export function useSaveUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...data }: Schema["PatchedUserRequest"] & { id?: string }) =>
      id ? api<User>(`admin/users/${id}`, "PATCH", data) : api<User>("admin/users", "POST", data),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useUnlockUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`admin/users/${id}/unlock`, "POST"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
}
