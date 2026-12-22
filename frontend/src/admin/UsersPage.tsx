import { useQuery } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { api, errorText, type Schema } from "@/api/client";
import { useCan } from "@/auth/session";
import { Badge } from "@/ui/Badge";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Empty, QueryState } from "@/ui/State";
import { Pager, Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { UserDialog } from "./UserDialog";
import { type User, useRoles, useUnlockUser, useUsers } from "./users";

export function UsersPage() {
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [history, setHistory] = useState<User | null>(null);
  const query = useUsers(useDeferredValue(text.trim()), page);
  const roles = useRoles();
  const unlock = useUnlockUser();
  const toast = useToast();
  const canManage = useCan()("users.manage");
  const roleName = (code: string) => roles.data?.find((r) => r.code === code)?.name ?? code;
  return (
    <>
      <div className="mb-3 flex gap-2">
        <input
          type="search"
          aria-label="Search users"
          placeholder="Search by name or email"
          className={`${inputClass} max-w-xs`}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setPage(1);
          }}
        />
        {canManage && (
          <Button variant="primary" className="ml-auto" onClick={() => setEditing("new")}>
            <UserPlus className="size-4" aria-hidden />
            Add user
          </Button>
        )}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <Empty title="No user matches your search" />
          ) : (
            <>
              <Table label="Users" headings={["User", "Role", "State", "Last sign-in", "Actions"]}>
                {data.results.map((user) => (
                  <tr key={user.id}>
                    <td>
                      <p className="font-medium">{user.display_name}</p>
                      <p className="text-muted">{user.username}</p>
                    </td>
                    <td>{user.roles.map(roleName).join(", ")}</td>
                    <td>
                      {!user.is_active ? (
                        <Badge tone="off">Turned off</Badge>
                      ) : user.is_locked ? (
                        <Badge tone="bad">Locked</Badge>
                      ) : (
                        <Badge tone="good">Active</Badge>
                      )}
                    </td>
                    <td className="whitespace-nowrap">{formatDateTime(user.last_login)}</td>
                    <td>
                      <div className="flex gap-1.5">
                        {canManage && (
                          <Button size="sm" onClick={() => setEditing(user)}>
                            Edit
                          </Button>
                        )}
                        <Button size="sm" onClick={() => setHistory(user)}>
                          Sign-ins
                        </Button>
                        {canManage && user.is_locked && (
                          <Button
                            size="sm"
                            onClick={() => unlock.mutate(user.id, { onError: (e) => toast(errorText(e), true) })}
                          >
                            Unlock
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </Table>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {editing && <UserDialog user={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {history && <LoginHistory user={history} onClose={() => setHistory(null)} />}
    </>
  );
}

const RESULTS = { success: "Signed in", failed: "Wrong password", locked: "Refused, account locked" };

function LoginHistory({ user, onClose }: { user: User; onClose: () => void }) {
  const query = useQuery({
    queryKey: ["logins", user.id],
    queryFn: () => api<Schema["PaginatedLoginEventList"]>(`admin/users/${user.id}/logins`),
  });
  return (
    <Dialog title={`Latest sign-ins of ${user.display_name}`} onClose={onClose}>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <Empty title="This person has not signed in yet" />
          ) : (
            <Table label="Sign-ins" headings={["Time", "Result", "Address"]}>
              {data.results.map((event) => (
                <tr key={event.id}>
                  <td>{formatDateTime(event.created_at)}</td>
                  <td>{RESULTS[event.result]}</td>
                  <td>{event.ip_address}</td>
                </tr>
              ))}
            </Table>
          )
        }
      </QueryState>
    </Dialog>
  );
}
