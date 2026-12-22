import { type FormEvent, useState } from "react";

import { errorText, fieldError } from "@/api/client";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { InputField, SelectField } from "@/ui/Field";
import { Notice } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { type User, useRoles, useSaveUser } from "./users";

const ADMIN_ROLES = ["super_admin", "admin"];

export function UserDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const [form, setForm] = useState({
    username: user?.username ?? "",
    display_name: user?.display_name ?? "",
    email: user?.email ?? "",
    role: user?.roles[0] ?? "standard",
    is_active: user?.is_active ?? true,
    password: "",
  });
  const canManageAdmins = useCan()("users.manage_admins");
  const roles = useRoles();
  const save = useSaveUser();
  const toast = useToast();
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const { password, role, ...rest } = form;
    save.mutate(
      { id: user?.id, ...rest, roles: [role], ...(password && { password }) },
      {
        onSuccess: () => {
          toast(user ? "The account was changed." : "The account was created.");
          onClose();
        },
      },
    );
  };
  const error = (name: string) => fieldError(save.error, name);
  const inField = ["username", "display_name", "email", "roles", "password", "new_password"].some(error);
  return (
    <Dialog title={user ? `Edit ${user.display_name}` : "Add user"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && !inField && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <InputField
          label="Name"
          required
          value={form.display_name}
          error={error("display_name")}
          onChange={(e) => set({ display_name: e.target.value })}
        />
        <InputField
          label="Username"
          required
          autoComplete="off"
          value={form.username}
          error={error("username")}
          onChange={(e) => set({ username: e.target.value })}
        />
        <InputField
          label="Email (optional)"
          type="email"
          value={form.email}
          error={error("email")}
          onChange={(e) => set({ email: e.target.value })}
        />
        <SelectField label="Role" value={form.role} error={error("roles")} onChange={(e) => set({ role: e.target.value })}>
          {roles.data
            ?.filter((r) => canManageAdmins || !ADMIN_ROLES.includes(r.code) || r.code === form.role)
            .map((r) => (
              <option key={r.code} value={r.code}>
                {r.name}
              </option>
            ))}
        </SelectField>
        <InputField
          label={user ? "New password (optional)" : "First password"}
          type="password"
          autoComplete="new-password"
          required={!user}
          hint={
            user
              ? "Signs the person out everywhere. They choose their own at the next sign-in."
              : "At least 12 characters. The person chooses their own at the first sign-in."
          }
          value={form.password}
          error={error("new_password") ?? error("password")}
          onChange={(e) => set({ password: e.target.value })}
        />
        {user && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="accent-accent size-4"
              checked={form.is_active}
              onChange={(e) => set({ is_active: e.target.checked })}
            />
            This account can sign in
          </label>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
