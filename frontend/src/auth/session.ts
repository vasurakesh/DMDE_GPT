import { useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type Me = Schema["Me"];

export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () => api<Schema["SessionState"]>("auth/session"),
    staleTime: 60_000,
  });
}

/** The signed-in person. Only for components inside the signed-in part of the app. */
export function useMe(): Me {
  const user = useSession().data?.user;
  if (!user) throw new Error("useMe needs a signed-in user");
  return user;
}

export function useCan() {
  const { permissions } = useMe();
  return (code: string) => permissions.includes(code);
}

export function useSignOut() {
  const client = useQueryClient();
  return async () => {
    await api("auth/logout", "POST").catch(() => {});
    // Nothing of this person may stay in memory for the next one.
    client.clear();
    client.setQueryData(["session"], { user: null });
  };
}
