import { MessageSquareQuote, NotebookPen, Plus } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Link } from "react-router";

import { useCan } from "@/auth/session";
import { inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Empty, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";

import { useNotes } from "./queries";

export function NotesPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-6">
      <h1 className="text-xl font-semibold">Notes</h1>
      <p className="text-muted mb-4">Only you can see these. Notes of a project are in the project.</p>
      <NoteList project={null} canEdit />
    </div>
  );
}

export function NoteList({ project, canEdit }: { project: string | null; canEdit: boolean }) {
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const search = useDeferredValue(text.trim());
  const query = useNotes(project, search, page);
  const allowed = useCan()("chat.use") && canEdit;
  return (
    <>
      <div className="mb-4 flex items-center justify-between gap-3">
        <input
          type="search"
          aria-label="Find a note"
          placeholder="Find a note"
          className={`${inputClass} max-w-xs`}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setPage(1);
          }}
        />
        {allowed && (
          <Link
            to={`/notes/new${project ? `?project=${project}` : ""}`}
            className="bg-accent text-accent-ink inline-flex h-9 shrink-0 items-center gap-2 rounded-lg px-3.5 font-medium hover:opacity-90"
          >
            <Plus className="size-4" aria-hidden />
            New note
          </Link>
        )}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <div className="rounded-xl border border-dashed">
              <Empty title={search ? "No note matches" : "No notes yet"}>
                {!search && allowed && "Write one, or keep an answer from a chat with its bookmark button."}
              </Empty>
            </div>
          ) : (
            <>
              <ul aria-label="Notes" className="divide-y rounded-xl border">
                {data.results.map((note) => {
                  const Icon = note.is_answer ? MessageSquareQuote : NotebookPen;
                  return (
                    <li key={note.id}>
                      <Link to={`/notes/${note.id}`} className="hover:bg-hover flex gap-3 px-3 py-3">
                        <Icon className="text-accent mt-0.5 size-4 shrink-0" aria-hidden />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium">{note.title}</span>
                          <span className="text-muted line-clamp-1">{note.preview}</span>
                        </span>
                        <span className="text-muted shrink-0 text-right text-[13px]">
                          {project && <span className="block">{note.author_name}</span>}
                          {formatDateTime(note.updated_at)}
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
