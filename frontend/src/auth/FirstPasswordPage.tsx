import { useQueryClient } from "@tanstack/react-query";

import { Button } from "@/ui/Button";
import { Logo } from "@/ui/Logo";

import { PasswordForm } from "./PasswordForm";
import { useSignOut } from "./session";

export function FirstPasswordPage() {
  const client = useQueryClient();
  const signOut = useSignOut();
  return (
    <main className="bg-panel grid min-h-dvh place-items-center p-4">
      <div className="bg-raised w-full max-w-sm rounded-2xl border p-7">
        <Logo className="mb-4 size-10" />
        <h1 className="text-xl font-semibold">Choose your own password</h1>
        <p className="text-muted mt-1 mb-6">An administrator set the current one, so replace it before you start.</p>
        <PasswordForm onDone={() => client.invalidateQueries({ queryKey: ["session"] })} />
        <Button variant="ghost" className="mt-3 -ml-3" onClick={signOut}>
          Sign out
        </Button>
      </div>
    </main>
  );
}
