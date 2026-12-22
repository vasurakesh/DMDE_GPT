import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, errorText, fieldError } from "@/api/client";
import { Button } from "@/ui/Button";
import { InputField } from "@/ui/Field";
import { Notice } from "@/ui/State";

export function PasswordForm({ onDone }: { onDone: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const change = useMutation({
    mutationFn: () => api("auth/password", "POST", { current_password: current, new_password: next }),
    onSuccess: () => {
      setCurrent("");
      setNext("");
      setRepeat("");
      onDone();
    },
  });
  const currentError = fieldError(change.error, "current_password");
  const nextError = fieldError(change.error, "new_password");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setMismatch(next !== repeat);
    if (next === repeat) change.mutate();
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      {change.isError && !currentError && !nextError && <Notice tone="danger">{errorText(change.error)}</Notice>}
      <InputField
        label="Current password"
        type="password"
        autoComplete="current-password"
        required
        value={current}
        error={currentError}
        onChange={(e) => setCurrent(e.target.value)}
      />
      <InputField
        label="New password"
        type="password"
        autoComplete="new-password"
        required
        hint="Use at least 12 characters. A few unrelated words work well."
        value={next}
        error={nextError}
        onChange={(e) => setNext(e.target.value)}
      />
      <InputField
        label="Repeat the new password"
        type="password"
        autoComplete="new-password"
        required
        value={repeat}
        error={mismatch ? "The two passwords are not the same." : undefined}
        onChange={(e) => setRepeat(e.target.value)}
      />
      <Button type="submit" variant="primary" busy={change.isPending}>
        Change password
      </Button>
    </form>
  );
}
