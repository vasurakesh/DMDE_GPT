import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { type FormEvent, useDeferredValue, useState } from "react";

import { api, errorText, fieldError, type Schema } from "@/api/client";
import { Button } from "@/ui/Button";
import { Confirm, Dialog } from "@/ui/Dialog";
import { Field, inputClass, InputField } from "@/ui/Field";
import { IconButton } from "@/ui/IconButton";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { useUsers } from "./users";

type Group = Schema["Group"];

function useChangeGroup() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, method, body }: { id?: string; method: "POST" | "PATCH" | "DELETE"; body?: unknown }) =>
      api(id ? `admin/groups/${id}` : "admin/groups", method, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["groups"] }),
  });
}

export function GroupsPage() {
  const query = useQuery({ queryKey: ["groups"], queryFn: () => api<Group[]>("admin/groups") });
  const [editing, setEditing] = useState<Group | "new" | null>(null);
  const [removing, setRemoving] = useState<Group | null>(null);
  const change = useChangeGroup();
  const toast = useToast();
  return (
    <>
      <div className="mb-3 flex items-center gap-2">
        <p className="text-muted mr-auto">Libraries and documents can be shared with a whole group.</p>
        <Button variant="primary" onClick={() => setEditing("new")}>
          <Plus className="size-4" aria-hidden />
          Add group
        </Button>
      </div>
      <QueryState query={query}>
        {(groups) =>
          groups.length === 0 ? (
            <div className="rounded-xl border">
              <Empty title="There is no group yet" />
            </div>
          ) : (
            <Table label="Groups" headings={["Group", "Members", "Actions"]}>
              {groups.map((group) => (
                <tr key={group.id}>
                  <td>
                    <p className="font-medium">{group.name}</p>
                    <p className="text-muted">{group.description}</p>
                  </td>
                  <td>{group.members.map((m) => m.display_name).join(", ") || "Nobody"}</td>
                  <td>
                    <div className="flex gap-1.5">
                      <Button size="sm" onClick={() => setEditing(group)}>
                        Edit
                      </Button>
                      <Button size="sm" onClick={() => setRemoving(group)}>
                        Remove
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </Table>
          )
        }
      </QueryState>
      {editing && <GroupDialog group={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {removing && (
        <Confirm
          title={`Remove ${removing.name}?`}
          text="Its members lose access to everything that was shared with this group."
          action="Remove"
          busy={change.isPending}
          onClose={() => setRemoving(null)}
          onConfirm={() =>
            change.mutate(
              { id: removing.id, method: "DELETE" },
              { onError: (error) => toast(errorText(error), true), onSettled: () => setRemoving(null) },
            )
          }
        />
      )}
    </>
  );
}

function GroupDialog({ group, onClose }: { group: Group | null; onClose: () => void }) {
  const [form, setForm] = useState({ name: group?.name ?? "", description: group?.description ?? "" });
  const [members, setMembers] = useState([...(group?.members ?? [])]);
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const users = useUsers(search, 1);
  const save = useChangeGroup();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { ...form, member_ids: members.map((m) => m.id) };
    save.mutate({ id: group?.id, method: group ? "PATCH" : "POST", body }, { onSuccess: onClose });
  };
  const matches = users.data?.results.filter((u) => u.is_active && !members.some((m) => m.id === u.id)) ?? [];
  return (
    <Dialog title={group ? `Edit ${group.name}` : "Add group"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && !fieldError(save.error, "name") && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <InputField
          label="Name"
          required
          value={form.name}
          error={fieldError(save.error, "name")}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <InputField
          label="Description (optional)"
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
        <Field label="Add members">
          {(props) => (
            <input
              {...props}
              type="search"
              autoComplete="off"
              placeholder="Type a name"
              className={inputClass}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </Field>
        {search && (
          <ul aria-label="Matches" className="max-h-40 divide-y overflow-y-auto rounded-lg border">
            {matches.map((user) => (
              <li key={user.id}>
                <button
                  type="button"
                  className="hover:bg-hover flex w-full items-baseline gap-2 px-3 py-2 text-left"
                  onClick={() => {
                    setMembers([...members, user]);
                    setText("");
                  }}
                >
                  {user.display_name}
                  <span className="text-muted text-[13px]">{user.username}</span>
                </button>
              </li>
            ))}
            {matches.length === 0 && <li className="text-muted px-3 py-2">Nobody else has this name.</li>}
          </ul>
        )}
        <ul aria-label="Members" className="flex flex-wrap gap-1.5">
          {members.map((member) => (
            <li key={member.id} className="bg-hover flex items-center gap-1 rounded-lg pl-2.5">
              {member.display_name}
              <IconButton
                label={`Remove ${member.display_name}`}
                onClick={() => setMembers(members.filter((m) => m.id !== member.id))}
              >
                <X className="size-3.5" />
              </IconButton>
            </li>
          ))}
        </ul>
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
