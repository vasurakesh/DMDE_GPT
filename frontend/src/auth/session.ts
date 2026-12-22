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

/** Change who is signed in. Nothing of one person may stay in memory for the next. */
export function useSetUser() {
  const client = useQueryClient();
  return (user: Me | null) => {
    client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== "session" });
    client.setQueryData(["session"], { user });
  };
}

export function useSignOut() {
  const setUser = useSetUser();
  return async () => {
    await api("auth/logout", "POST").catch(() => {});
    setUser(null);
  };
}
