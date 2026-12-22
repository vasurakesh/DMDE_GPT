import { BookPlus, Check, Copy, Download, EllipsisVertical, Pencil, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { errorText } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan } from "@/auth/session";
import { type Citation, CitationList, CitationPanel } from "@/chat/Citations";
import { Markdown, useCopy } from "@/chat/Markdown";
import { textFile } from "@/knowledge/PasteDialog";
import { useLibraries, useRefreshKnowledge } from "@/knowledge/queries";
import { Button } from "@/ui/Button";
import { Confirm, Dialog } from "@/ui/Dialog";
import { inputClass, InputField } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Menu, MenuItem } from "@/ui/Menu";
import { Empty, Notice, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { type Note, useChangeNote, useNote } from "./queries";

export function NotePage() {
  const { id = "" } = useParams();
  return <QueryState query={useNote(id)}>{(note) => <Content key={id} note={note} />}</QueryState>;
}

/** The text without citation numbers, which mean nothing outside of the note. */
const plainText = (note: Note) => (note.citations.length ? note.body?.replace(/ ?\[\d{1,3}\]/g, "") : note.body) ?? "";

function Content({ note }: { note: Note }) {
  const [editing, setEditing] = useState(false);
  const [dialog, setDialog] = useState<"source" | "delete" | null>(null);
  const [citation, setCitation] = useState<Citation | null>(null);
  const { copied, copy } = useCopy();
  const change = useChangeNote();
  const navigate = useNavigate();
  const toast = useToast();
  const can = useCan();
  const home = note.project ? `/projects/${note.project}/notes` : "/notes";
  const download = () => {
    const url = URL.createObjectURL(textFile(note.title, note.body ?? ""));
    const link = Object.assign(document.createElement("a"), { href: url, download: `${note.title}.md` });
    link.click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="flex h-full">
      <div className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl px-4 py-6">
          <nav aria-label="Breadcrumb" className="text-muted mb-1 text-[13px]">
            <Link to={home} className="hover:text-ink">
              {note.project ? `${note.project_name}: notes` : "Notes"}
            </Link>
          </nav>
          {editing ? (
            <Editor note={note} onSaved={() => setEditing(false)} onCancel={() => setEditing(false)} />
          ) : (
            <article aria-label="Note">
              <div className="flex items-start gap-1">
                <div className="mr-auto min-w-0">
                  <h1 className="text-xl font-semibold wrap-anywhere">{note.title}</h1>
                  <p className="text-muted text-[13px]">
                    {note.is_answer ? "Answer kept" : "Written"} by {note.author_name}. Last changed{" "}
                    {formatDateTime(note.updated_at)}
                    {note.changed_by_name && ` by ${note.changed_by_name}`}.
                  </p>
                </div>
                {note.can_edit && (
                  <Button onClick={() => setEditing(true)}>
                    <Pencil className="size-4" aria-hidden />
                    Edit
                  </Button>
                )}
                <IconButton label={copied ? "Copied" : "Copy note"} onClick={() => copy(note.body ?? "")}>
                  {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
                </IconButton>
                <Menu
                  trigger={
                    <IconButton label="More">
                      <EllipsisVertical className="size-4" />
                    </IconButton>
                  }
                >
                  <MenuItem icon={<Download className="size-4" />} onSelect={download}>
                    Download as Markdown
                  </MenuItem>
                  {can("knowledge.use") && (
                    <MenuItem icon={<BookPlus className="size-4" />} onSelect={() => setDialog("source")}>
                      Add to the sources
                    </MenuItem>
                  )}
                  {note.can_edit && (
                    <MenuItem danger icon={<Trash2 className="size-4" />} onSelect={() => setDialog("delete")}>
                      Delete
                    </MenuItem>
                  )}
                </Menu>
              </div>
              <div className="mt-5">
                {note.body ? (
                  <Markdown
                    text={note.body}
                    citations={note.citations.filter((c) => c.is_available).map((c) => c.number)}
                    onCitation={(number) => setCitation(note.citations.find((c) => c.number === number) ?? null)}
                  />
                ) : (
                  <p className="text-muted">This note is empty.</p>
                )}
                <CitationList citations={note.citations} onOpen={setCitation} />
              </div>
            </article>
          )}
        </div>
      </div>
      {citation && <CitationPanel citation={citation} onClose={() => setCitation(null)} />}
      {dialog === "source" && <AddToSources note={note} onClose={() => setDialog(null)} />}
      {dialog === "delete" && (
        <Confirm
          title={`Delete ${note.title}?`}
          text={note.project ? "The note disappears for every member of the project." : "The note disappears."}
          action="Delete"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            change.mutate(
              { path: `notes/${note.id}`, method: "DELETE" },
              {
                onSuccess: () => navigate(home),
                onError: (error) => toast(errorText(error), true),
              },
            )
          }
        />
      )}
    </div>
  );
}

export function NewNotePage() {
  const [params] = useSearchParams();
  const project = params.get("project");
  const navigate = useNavigate();
  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <h1 className="text-xl font-semibold">New note</h1>
      <Editor
        project={project}
        onSaved={(note) => navigate(`/notes/${note.id}`, { replace: true })}
        onCancel={() => navigate(project ? `/projects/${project}/notes` : "/notes")}
      />
    </div>
  );
}

interface EditorProps {
  /** Leave out to write a new one. */
  note?: Note;
  project?: string | null;
  onSaved: (note: Note) => void;
  onCancel: () => void;
}

function Editor({ note, project, onSaved, onCancel }: EditorProps) {
  const [form, setForm] = useState({ title: note?.title ?? "", body: note?.body ?? "" });
  // The one that this editor started from, even if the note is loaded again meanwhile.
  const [revision] = useState(note?.revision);
  const save = useChangeNote();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      note
        ? { path: `notes/${note.id}`, method: "PATCH", body: { ...form, revision } }
        : { path: "notes", method: "POST", body: { ...form, project } },
      { onSuccess: onSaved },
    );
  };
  return (
    <form onSubmit={submit} className="space-y-4 pt-2">
      {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
      <InputField
        label="Title"
        required
        autoFocus
        maxLength={200}
        value={form.title}
        onChange={(e) => setForm({ ...form, title: e.target.value })}
      />
      <div>
        <label htmlFor="note-text" className="mb-1.5 block font-medium">
          Text
        </label>
        <textarea
          id="note-text"
          rows={18}
          maxLength={200_000}
          className={`${inputClass} text-[15px] leading-relaxed`}
          value={form.body}
          onChange={(e) => setForm({ ...form, body: e.target.value })}
        />
        <p className="text-muted mt-1.5 text-[13px]">
          Markdown works, such as **bold**, lists and tables.
          {!!note?.citations.length && " Keep the numbers in square brackets. They lead to the sources."}
        </p>
      </div>
      <div className="flex justify-end gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <Button type="submit" variant="primary" busy={save.isPending} disabled={!form.title.trim()}>
          Save
        </Button>
      </div>
    </form>
  );
}

/** A copy of the note becomes a document, so that answers can use and cite it. */
function AddToSources({ note, onClose }: { note: Note; onClose: () => void }) {
  const query = useLibraries(note.project);
  const refresh = useRefreshKnowledge();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const add = async (library: string, name: string) => {
    setBusy(true);
    try {
      await upload(`knowledge/libraries/${library}/documents`, textFile(note.title, plainText(note)), () => {});
      refresh();
      toast(`A copy was added to ${name}. Later changes to the note do not reach it.`);
      onClose();
    } catch (problem) {
      setError(errorText(problem));
      setBusy(false);
    }
  };
  return (
    <Dialog title="Add a copy to the sources" onClose={onClose}>
      {error && <Notice tone="danger">{error}</Notice>}
      <p className="text-muted mb-3">Answers can then find the text and cite it, like any other document.</p>
      <QueryState query={query}>
        {(all) => {
          const open = all.filter((l) => l.level !== "view" && (note.project ? l.project === note.project : !l.project));
          if (open.length === 0 || !note.body) {
            return <Empty title={note.body ? "There is no place that you can add to" : "The note is empty"} />;
          }
          return (
            <ul className="divide-y rounded-lg border">
              {open.map((library) => (
                <li key={library.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0 truncate">{library.name}</span>
                  <Button size="sm" busy={busy} onClick={() => add(library.id, library.name)}>
                    Add here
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
