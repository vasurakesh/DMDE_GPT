import { Link2, Plus, Unlink } from "lucide-react";
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router";

import { errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import { LibraryCard, LibraryDialog } from "@/knowledge/LibrariesPage";
import { useLibraries } from "@/knowledge/queries";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { Empty, Notice, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { type ProjectDetail, useChangeProject } from "./queries";

export function ProjectSources() {
  const project = useOutletContext<ProjectDetail>();
  const query = useLibraries(project.id);
  const [dialog, setDialog] = useState<"notebook" | "connect" | null>(null);
  const change = useChangeProject();
  const navigate = useNavigate();
  const toast = useToast();
  const can = useCan();
  const canEdit = can("projects.use") && can("knowledge.use") && project.level !== "view";
  const hidden = project.closed_libraries;
  return (
    <QueryState query={query}>
      {(all) => {
        const notebooks = all.filter((library) => library.project === project.id);
        const connected = all.filter((library) => library.project !== project.id);
        return (
          <div className="space-y-8">
            <section aria-labelledby="notebooks">
              <div className="mb-3 flex items-center justify-between gap-3">
                <div>
                  <h2 id="notebooks" className="font-semibold">
                    Notebooks
                  </h2>
                  <p className="text-muted">Documents of this project. Every member can open them.</p>
                </div>
                {canEdit && (
                  <Button onClick={() => setDialog("notebook")}>
                    <Plus className="size-4" aria-hidden />
                    New notebook
                  </Button>
                )}
              </div>
              {notebooks.length === 0 ? (
                <div className="rounded-xl border border-dashed">
                  <Empty title="No notebook yet" />
                </div>
              ) : (
                <ul className="grid gap-3 sm:grid-cols-2">
                  {notebooks.map((library) => (
                    <li key={library.id}>
                      <LibraryCard library={library} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-labelledby="connected">
              <div className="mb-3 flex items-center justify-between gap-3">
                <div>
                  <h2 id="connected" className="font-semibold">
                    Connected libraries
                  </h2>
                  <p className="text-muted">
                    Answers use them for members who can open them. Connecting gives nobody access.
                  </p>
                </div>
                {canEdit && (
                  <Button onClick={() => setDialog("connect")}>
                    <Link2 className="size-4" aria-hidden />
                    Connect a library
                  </Button>
                )}
              </div>
              {connected.length > 0 && (
                <ul className="grid gap-3 sm:grid-cols-2">
                  {connected.map((library) => (
                    <li key={library.id} className="space-y-1.5">
                      <LibraryCard library={library} />
                      {canEdit && (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`Disconnect ${library.name}`}
                          onClick={() =>
                            change.mutate(
                              { path: `${project.id}/libraries/${library.id}`, method: "DELETE" },
                              { onError: (error) => toast(errorText(error), true) },
                            )
                          }
                        >
                          <Unlink className="size-4" aria-hidden />
                          Disconnect
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {connected.length === 0 && hidden === 0 && (
                <div className="rounded-xl border border-dashed">
                  <Empty title="No library is connected" />
                </div>
              )}
              {hidden > 0 && (
                <p className="text-muted mt-3">
                  {hidden === 1 ? "1 connected library is" : `${hidden} connected libraries are`} closed to you, so your
                  answers do not use {hidden === 1 ? "it" : "them"}. Ask a manager of the project about access.
                </p>
              )}
            </section>
            {dialog === "notebook" && (
              <LibraryDialog
                project={project.id}
                onClose={() => setDialog(null)}
                onSaved={(made) => navigate(`/knowledge/libraries/${made.id}`)}
              />
            )}
            {dialog === "connect" && (
              <Connect project={project.id} taken={all.map((l) => l.id)} onClose={() => setDialog(null)} />
            )}
          </div>
        );
      }}
    </QueryState>
  );
}

function Connect({ project, taken, onClose }: { project: string; taken: string[]; onClose: () => void }) {
  const query = useLibraries();
  const change = useChangeProject();
  return (
    <Dialog title="Connect a library" onClose={onClose}>
      {change.isError && <Notice tone="danger">{errorText(change.error)}</Notice>}
      <QueryState query={query}>
        {(all) => {
          const free = all.filter((l) => !l.project && !l.is_personal && !taken.includes(l.id));
          if (free.length === 0) {
            return <Empty title="No other library">Make one under Knowledge, or add files to a notebook here.</Empty>;
          }
          return (
            <ul aria-label="Libraries" className="max-h-80 divide-y overflow-y-auto rounded-lg border">
              {free.map((library) => (
                <li key={library.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0 truncate">{library.name}</span>
                  <Button
                    size="sm"
                    busy={change.isPending}
                    onClick={() =>
                      change.mutate({ path: `${project}/libraries/${library.id}`, method: "PUT" }, { onSuccess: onClose })
                    }
                  >
                    Connect
                  </Button>
                </li>
              ))}
            </ul>
          );
        }}
      </QueryState>
    </Dialog>
  );
}
