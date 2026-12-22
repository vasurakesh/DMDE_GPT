import { FolderKanban, Lock, Plus, Users } from "lucide-react";
import { type FormEvent, useDeferredValue, useState } from "react";
import { Link, useNavigate } from "react-router";

import { errorText, fieldError } from "@/api/client";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { inputClass, InputField } from "@/ui/Field";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";

import { type Project, useChangeProject, useProjects } from "./queries";

export function ProjectsPage() {
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const search = useDeferredValue(text.trim());
  const query = useProjects(search, page);
  const canUse = useCan()("projects.use");
  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-semibold">Projects</h1>
        {canUse && (
          <Button variant="primary" onClick={() => setAdding(true)}>
            <Plus className="size-4" aria-hidden />
            New project
          </Button>
        )}
      </div>
      <input
        type="search"
        aria-label="Find a project"
        placeholder="Find a project"
        className={`${inputClass} mb-6 max-w-xs`}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setPage(1);
        }}
      />
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <Empty title={search ? "No project matches" : "There is no project yet"}>
              {!search &&
                (canUse
                  ? "A project keeps chats, documents, notes and instructions together, for you or for a team."
                  : "Projects that others add you to will appear here.")}
            </Empty>
          ) : (
            <>
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {data.results.map((project) => (
                  <li key={project.id}>
                    <Card project={project} />
                  </li>
                ))}
              </ul>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {adding && <NewProject onClose={() => setAdding(false)} />}
    </div>
  );
}

function Card({ project }: { project: Project }) {
  const Icon = project.is_shared ? Users : Lock;
  return (
    <Link
      to={`/projects/${project.id}`}
      className="bg-raised hover:border-accent flex h-full flex-col rounded-xl border p-4"
    >
      <span className="flex items-center gap-2 font-medium">
        <FolderKanban className="text-accent size-4.5 shrink-0" aria-hidden />
        <span className="truncate">{project.name}</span>
      </span>
      {project.description && <span className="text-muted mt-1 line-clamp-2">{project.description}</span>}
      <span className="text-muted mt-auto flex items-center gap-1 pt-3 text-[13px]">
        <Icon className="size-3.5" aria-hidden />
        {project.is_shared ? `Owned by ${project.owner_name}` : "Only you"}
      </span>
    </Link>
  );
}

function NewProject({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState({ name: "", description: "" });
  const save = useChangeProject<Project>();
  const navigate = useNavigate();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate({ method: "POST", body: form }, { onSuccess: (made) => navigate(`/projects/${made.id}`) });
  };
  return (
    <Dialog title="New project" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <InputField
          label="Name"
          required
          autoFocus
          maxLength={120}
          value={form.name}
          error={fieldError(save.error, "name")}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <InputField
          label="Description (optional)"
          hint="Answers in the project know it."
          maxLength={500}
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Create
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
