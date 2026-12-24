import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";

import { api, errorText } from "@/api/client";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { inputClass } from "@/ui/Field";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Pager, Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { useUsers } from "./users";

interface Owned {
  id: string;
  name: string;
  owner: string;
  owner_name: string;
  owner_is_active: boolean;
  document_count?: number;
  is_imported?: boolean;
}

interface Page {
  count: number;
  next?: string | null;
  previous?: string | null;
  results: Owned[];
}

/** Whose each library or project is. What is inside stays closed to administrators. */
export function Owners({ path, title }: { path: "libraries" | "projects"; title: string }) {
  const [page, setPage] = useState(1);
  const [changing, setChanging] = useState<Owned | null>(null);
  const query = useQuery({
    queryKey: ["admin-owners", path, page],
    queryFn: () => api<Page>(`admin/${path}?page=${page}`),
  });
  const client = useQueryClient();
  const toast = useToast();
  const mark = useMutation({
    mutationFn: ({ id, ...change }: { id: string; is_imported: boolean }) => api(`admin/${path}/${id}`, "PATCH", change),
    onSuccess: () => client.invalidateQueries({ queryKey: ["admin-owners"] }),
    onError: (error) => toast(errorText(error), true),
  });
  return (
    <section aria-labelledby="owners">
      <h2 id="owners" className="mb-2 font-semibold">
        {title}
      </h2>
      {path === "libraries" && (
        <p className="text-muted mb-2">
          Tick “Imported material” for libraries with approved documents from outside, such as standards or papers. Research can then be
          limited to them, or leave them out.
        </p>
      )}
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <div className="rounded-xl border">
              <Empty title="There is none yet" />
            </div>
          ) : (
            <>
              <Table label={title} headings={["Name", ...(path === "libraries" ? ["Documents", "Imported material"] : []), "Owner", "Actions"]}>
                {data.results.map((item) => (
                  <tr key={item.id}>
                    <td className="font-medium">{item.name}</td>
                    {path === "libraries" && <td className="tabular-nums">{item.document_count}</td>}
                    {path === "libraries" && (
                      <td>
                        <input
                          type="checkbox"
                          aria-label={`${item.name} contains approved material from outside`}
                          className="accent-accent size-4"
                          checked={item.is_imported}
                          disabled={mark.isPending}
                          onChange={(e) => mark.mutate({ id: item.id, is_imported: e.target.checked })}
                        />
                      </td>
                    )}
                    <td>
                      {item.owner_name}
                      {!item.owner_is_active && <span className="text-danger ml-2 text-[13px]">Account turned off</span>}
                    </td>
                    <td>
                      <Button size="sm" onClick={() => setChanging(item)}>
                        Change owner
                      </Button>
                    </td>
                  </tr>
                ))}
              </Table>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {changing && <OwnerDialog path={path} item={changing} onClose={() => setChanging(null)} />}
    </section>
  );
}

function OwnerDialog({ path, item, onClose }: { path: string; item: Owned; onClose: () => void }) {
  const [text, setText] = useState("");
  const users = useUsers(useDeferredValue(text.trim()), 1);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (owner: string) => api(`admin/${path}/${item.id}`, "PATCH", { owner }),
    onSuccess: () => {
      onClose();
      return client.invalidateQueries({ queryKey: ["admin-owners"] });
    },
  });
  return (
    <Dialog title={`New owner of ${item.name}`} onClose={onClose}>
      {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
      <p className="text-muted mb-3">
        The new owner can read, change, share and delete everything in it. {item.owner_name} loses these rights.
      </p>
      <input
        type="search"
        aria-label="Find a person"
        placeholder="Type a name"
        className={inputClass}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <ul aria-label="People" className="mt-3 max-h-60 divide-y overflow-y-auto rounded-lg border">
        {users.data?.results
          .filter((user) => user.is_active && user.id !== item.owner)
          .map((user) => (
            <li key={user.id} className="flex items-center justify-between px-3 py-2">
              {user.display_name}
              <Button size="sm" busy={save.isPending} onClick={() => save.mutate(user.id)}>
                Choose
              </Button>
            </li>
          ))}
      </ul>
    </Dialog>
  );
}
