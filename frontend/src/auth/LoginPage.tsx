import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, errorText } from "@/api/client";
import { Button } from "@/ui/Button";
import { InputField } from "@/ui/Field";
import { Logo } from "@/ui/Logo";
import { Notice } from "@/ui/State";

import type { Me } from "./session";

export function LoginPage() {
  const client = useQueryClient();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api<Me>("auth/login", "POST", { username, password }),
    onSuccess: (user) => {
      client.clear();
      client.setQueryData(["session"], { user });
    },
    onError: () => setPassword(""),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate();
  };
  return (
    <main className="bg-panel grid min-h-dvh place-items-center p-4">
      <form onSubmit={submit} className="bg-raised w-full max-w-sm space-y-4 rounded-2xl border p-7">
        <div className="mb-6">
          <Logo className="mb-4 size-10" />
          <h1 className="text-xl font-semibold">Sign in to DMDEGPT</h1>
          <p className="text-muted mt-1">Use the account your administrator gave you.</p>
        </div>
        {login.isError && <Notice tone="danger">{errorText(login.error)}</Notice>}
        <InputField
          label="Username"
          autoComplete="username"
          autoFocus
          required
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <InputField
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" variant="primary" className="w-full" busy={login.isPending}>
          Sign in
        </Button>
      </form>
    </main>
  );
}
