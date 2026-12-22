import { FolderOpen, Lock, Plus, Search, Users } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";

import { errorText, fieldError } from "@/api/client";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { inputClass, InputField } from "@/ui/Field";
import { Empty, Notice, QueryState } from "@/ui/State";

import { type Library, useChangeKnowledge, useLibraries } from "./queries";

export function LibrariesPage() {
  const query = useLibraries();
  const canUse = useCan()("knowledge.use");
  const [adding, setAdding] = useState(false);
  const [text, setText] = useState("");
  const navigate = useNavigate();
  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-semibold">Knowledge</h1>
        {canUse && (
          <Button variant="primary" onClick={() => setAdding(true)}>
            <Plus className="size-4" aria-hidden />
            New library
          </Button>
        )}
      </div>
      <form
        role="search"
        className="mb-6 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (text.trim()) navigate(`/knowledge/search?${new URLSearchParams({ q: text.trim() })}`);
        }}
      >
        <input
          type="search"
          aria-label="Search in all documents"
          placeholder="Search in all documents, by meaning or by exact words"
          className={inputClass}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <Button type="submit">
          <Search className="size-4" aria-hidden />
          Search
        </Button>
      </form>
      <QueryState query={query}>
        {(all) => {
          // Notebooks are shown in their projects.
          const libraries = all.filter((library) => !library.project);
          return libraries.length === 0 ? (
            <Empty title="There is no library yet">
              {canUse
                ? "Make one, add documents to it, and ask questions about them in a chat."
                : "Libraries that others share with you will appear here."}
            </Empty>
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {libraries.map((library) => (
                <li key={library.id}>
                  <LibraryCard library={library} />
                </li>
              ))}
            </ul>
          );
        }}
      </QueryState>
      {adding && (
        <LibraryDialog onClose={() => setAdding(false)} onSaved={(made) => navigate(`/knowledge/libraries/${made.id}`)} />
      )}
    </div>
  );
}

export function LibraryCard({ library }: { library: Library }) {
  const count = library.document_count;
  const everyone = library.is_shared ? `Shared by ${library.owner_name}` : "Only you";
  return (
    <Link
      to={`/knowledge/libraries/${library.id}`}
      className="bg-raised hover:border-accent flex h-full flex-col rounded-xl border p-4"
    >
      <span className="flex items-center gap-2 font-medium">
        <FolderOpen className="text-accent size-4.5 shrink-0" aria-hidden />
        <span className="truncate">{library.name}</span>
      </span>
      {library.description && <span className="text-muted mt-1 line-clamp-2">{library.description}</span>}
      <span className="text-muted mt-auto flex items-center justify-between pt-3 text-[13px]">
        <span>
          {count.toLocaleString()} {count === 1 ? "document" : "documents"}
        </span>
        <span className="flex items-center gap-1">
          {library.is_shared || library.project ? <Users className="size-3.5" aria-hidden /> : <Lock className="size-3.5" aria-hidden />}
          {library.project ? "Members of the project" : everyone}
        </span>
      </span>
    </Link>
  );
}

interface DialogProps {
  library?: Library;
  /** Makes a notebook in this project instead of a library. */
  project?: string;
  onClose: () => void;
  onSaved?: (library: Library) => void;
}

export function LibraryDialog({ library, project, onClose, onSaved }: DialogProps) {
  const [form, setForm] = useState({ name: library?.name ?? "", description: library?.description ?? "" });
  const save = useChangeKnowledge<Library>();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      { path: library ? `libraries/${library.id}` : "libraries", method: library ? "PATCH" : "POST", body: project ? { ...form, project } : form },
      {
        onSuccess: (saved) => {
          onSaved?.(saved);
          onClose();
        },
      },
    );
  };
  return (
    <Dialog title={`${library ? "Edit" : "New"} ${project || library?.project ? "notebook" : "library"}`} onClose={onClose}>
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
          maxLength={500}
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            {library ? "Save" : "Create"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
