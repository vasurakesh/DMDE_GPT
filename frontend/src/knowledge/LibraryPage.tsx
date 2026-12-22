import { ClipboardPaste, EllipsisVertical, GitCompareArrows, Lock, MessageSquareText, Pencil, Trash2, Users } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import { type AskAbout, EVERYTHING, MAX_COMPARED } from "@/chat/sources";
import { Button } from "@/ui/Button";
import { Confirm } from "@/ui/Dialog";
import { inputClass } from "@/ui/Field";
import { formatBytes, formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Menu, MenuItem } from "@/ui/Menu";
import { Empty, QueryState } from "@/ui/State";
import { Pager, Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { LibraryAccessDialog } from "./AccessDialog";
import { LibraryDialog } from "./LibrariesPage";
import { PasteDialog } from "./PasteDialog";
import { PlaceLinks } from "./Place";
import { type Document, type Library, useChangeKnowledge, useDocuments, useLibrary } from "./queries";
import { Status } from "./Status";
import { UploadArea, UploadButton, useUploads } from "./UploadArea";

export function LibraryPage() {
  const { id = "" } = useParams();
  return <QueryState query={useLibrary(id)}>{(library) => <Content key={id} library={library} />}</QueryState>;
}

function Content({ library }: { library: Library }) {
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const [chosen, setChosen] = useState<Document[]>([]);
  const [dialog, setDialog] = useState<"share" | "edit" | "delete" | "paste" | null>(null);
  const query = useDocuments({ library: library.id, search: useDeferredValue(text.trim()), page });
  const uploads = useUploads(`knowledge/libraries/${library.id}/documents`);
  const change = useChangeKnowledge();
  const navigate = useNavigate();
  const toast = useToast();
  const can = useCan();
  const kind = library.project ? "notebook" : "library";
  const canEdit = can("knowledge.use") && library.level !== "view";
  const canManage = can("knowledge.use") && library.level === "manage" && !library.is_personal;
  const failed = { onError: (error: unknown) => toast(errorText(error), true) };

  const ask = (mode: AskAbout["mode"]) => {
    const documents = chosen.map(({ id }) => id);
    const sources = chosen.length ? { ...EVERYTHING, documents } : { ...EVERYTHING, libraries: [library.id] };
    navigate(library.project ? `/projects/${library.project}` : "/", { state: { sources, mode } satisfies AskAbout });
  };
  const toggle = (document: Document) =>
    setChosen(
      chosen.some((d) => d.id === document.id) ? chosen.filter((d) => d.id !== document.id) : [...chosen, document],
    );
  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <nav aria-label="Breadcrumb" className="text-muted mb-1 text-[13px]">
        <PlaceLinks project={library.project} projectName={library.project_name} />
      </nav>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="mr-auto min-w-0">
          <h1 className="truncate text-xl font-semibold">{library.name}</h1>
          {library.description && <p className="text-muted">{library.description}</p>}
        </div>
        {can("chat.use") && library.document_count > 0 && (
          <>
            {chosen.length > 1 && chosen.length <= MAX_COMPARED && (
              <Button onClick={() => ask("compare")}>
                <GitCompareArrows className="size-4" aria-hidden />
                Compare
              </Button>
            )}
            <Button onClick={() => ask("ask")}>
              <MessageSquareText className="size-4" aria-hidden />
              {chosen.length ? `Ask about ${chosen.length} chosen` : `Ask about this ${kind}`}
            </Button>
          </>
        )}
        {canManage && !library.project && (
          <Button onClick={() => setDialog("share")}>
            <Users className="size-4" aria-hidden />
            Share
          </Button>
        )}
        {canEdit && (
          <Button onClick={() => setDialog("paste")}>
            <ClipboardPaste className="size-4" aria-hidden />
            Paste text
          </Button>
        )}
        {canEdit && <UploadButton label="Add files" multiple variant="primary" onFiles={uploads.add} />}
        {canManage && (
          <Menu
            trigger={
              <IconButton label="More">
                <EllipsisVertical className="size-4" />
              </IconButton>
            }
          >
            <MenuItem icon={<Pencil className="size-4" />} onSelect={() => setDialog("edit")}>
              Edit
            </MenuItem>
            <MenuItem danger icon={<Trash2 className="size-4" />} onSelect={() => setDialog("delete")}>
              Delete {kind}
            </MenuItem>
          </Menu>
        )}
      </div>
      <input
        type="search"
        aria-label="Find a document"
        placeholder="Find by title or tag"
        className={`${inputClass} mb-3 max-w-xs`}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setPage(1);
        }}
      />
      <UploadArea uploads={canEdit ? uploads : { ...uploads, add: async () => {} }}>
        <QueryState query={query}>
          {(data) =>
            data.results.length === 0 ? (
              <div className="rounded-xl border border-dashed">
                <Empty title={text ? "No document matches" : "No documents yet"}>
                  {!text && canEdit && "Drop files here, or use Add files. PDF, Office, text, web pages, e-books and scans work."}
                </Empty>
              </div>
            ) : (
              <>
                <Table label="Documents" headings={["Choose", "Document", "State", "Size", "Changed"]}>
                  {data.results.map((document) => (
                    <Row
                      key={document.id}
                      document={document}
                      canEdit={canEdit}
                      isChosen={chosen.some((d) => d.id === document.id)}
                      onToggle={() => toggle(document)}
                      onRetry={() =>
                        change.mutate({ path: `versions/${document.latest.id}/retry`, method: "POST" }, failed)
                      }
                    />
                  ))}
                </Table>
                <Pager page={page} data={data} onChange={setPage} />
              </>
            )
          }
        </QueryState>
      </UploadArea>
      {dialog === "share" && (
        <LibraryAccessDialog id={library.id} name={library.name} onClose={() => setDialog(null)} />
      )}
      {dialog === "paste" && <PasteDialog onClose={() => setDialog(null)} onFile={(file) => uploads.add([file])} />}
      {dialog === "edit" && <LibraryDialog library={library} onClose={() => setDialog(null)} />}
      {dialog === "delete" && (
        <Confirm
          title={`Delete ${library.name}?`}
          text={`The ${kind} and all of its documents disappear for everyone, and answers can no longer use them.`}
          action="Delete"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            change.mutate(
              { path: `libraries/${library.id}`, method: "DELETE" },
              { ...failed, onSuccess: () => navigate(library.project ? `/projects/${library.project}/sources` : "/knowledge") },
            )
          }
        />
      )}
    </div>
  );
}

interface RowProps {
  document: Document;
  canEdit: boolean;
  isChosen: boolean;
  onToggle: () => void;
  onRetry: () => void;
}

function Row({ document, canEdit, isChosen, onToggle, onRetry }: RowProps) {
  const { latest } = document;
  return (
    <tr>
      <td>
        <input
          type="checkbox"
          aria-label={`Choose ${document.title}`}
          className="accent-accent size-4 align-middle"
          disabled={!document.current_version}
          checked={isChosen}
          onChange={onToggle}
        />
      </td>
      <td className="max-w-80">
        <Link to={`/knowledge/documents/${document.id}`} className="font-medium hover:underline">
          {document.title}
        </Link>
        {document.is_restricted && (
          <span className="text-muted ml-2 inline-flex items-center gap-1 text-[13px]">
            <Lock className="size-3.5" aria-hidden />
            Restricted
          </span>
        )}
        <Tags tags={document.tags} />
      </td>
      <td>
        <Status version={latest} />
        {latest.status === "failed" && canEdit && (
          <Button size="sm" className="mt-1" onClick={onRetry}>
            Try again
          </Button>
        )}
      </td>
      <td className="whitespace-nowrap">
        {formatBytes(latest.size_bytes)}
        {latest.page_count && <span className="text-muted block text-[13px]">{latest.page_count === 1 ? "1 page" : `${latest.page_count} pages`}</span>}
      </td>
      <td className="whitespace-nowrap">{formatDateTime(latest.created_at)}</td>
    </tr>
  );
}

export function Tags({ tags = [] }: { tags?: string[] }) {
  if (tags.length === 0) return null;
  return (
    <span className="mt-1 flex flex-wrap gap-1">
      {tags.map((tag) => (
        <span key={tag} className="bg-hover rounded px-1.5 py-0.5 text-xs">
          {tag}
        </span>
      ))}
    </span>
  );
}
