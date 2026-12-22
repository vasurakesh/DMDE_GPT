import {
  ChevronLeft,
  ChevronRight,
  Download,
  EllipsisVertical,
  Lock,
  MessageSquareText,
  Pencil,
  Trash2,
} from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { errorText, fieldError } from "@/api/client";
import { useCan } from "@/auth/session";
import { type AskAbout, EVERYTHING } from "@/chat/sources";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Confirm, Dialog } from "@/ui/Dialog";
import { inputClass, InputField } from "@/ui/Field";
import { formatBytes, formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Menu, MenuItem } from "@/ui/Menu";
import { Empty, Loading, Notice, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { DocumentAccessDialog } from "./AccessDialog";
import { Tags } from "./LibraryPage";
import { MarkedText, PageImage, PlaceLinks } from "./Place";
import {
  type Chunk,
  type DocumentDetail,
  isBusy,
  useChangeKnowledge,
  useChanges,
  useChunk,
  useDocument,
  useSections,
  type Version,
} from "./queries";
import { Status } from "./Status";
import { UploadArea, UploadButton, useUploads } from "./UploadArea";

export function DocumentPage() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const passage = params.get("passage");
  const query = useDocument(id);
  const chunk = useChunk(passage);
  if (passage && chunk.isLoading) return <Loading label="Finding the passage" />;
  return (
    <QueryState query={query}>
      {(document) => <Content key={`${id}/${passage}`} document={document} passage={chunk.data} />}
    </QueryState>
  );
}

type Tab = "pages" | "text" | "versions";

function Content({ document, passage }: { document: DocumentDetail; passage?: Chunk }) {
  const ready = document.versions.filter((v) => v.status === "ready");
  const wanted = passage?.version ?? document.current_version;
  const [versionId, setVersionId] = useState(wanted);
  const version = ready.find((v) => v.id === versionId) ?? ready.find((v) => v.id === document.current_version);
  const [tab, setTab] = useState<Tab | null>(null);
  const [dialog, setDialog] = useState<"edit" | "access" | "delete" | null>(null);
  const uploads = useUploads(`knowledge/documents/${document.id}/versions`);
  const change = useChangeKnowledge();
  const navigate = useNavigate();
  const toast = useToast();
  const can = useCan();
  const canEdit = can("knowledge.use") && document.level !== "view";
  const canManage = can("knowledge.use") && document.level === "manage";
  const tabs: { value: Tab; label: string }[] = [
    ...(version?.page_count ? [{ value: "pages" as const, label: "Pages" }] : []),
    ...(version ? [{ value: "text" as const, label: "Text" }] : []),
    { value: "versions", label: `Versions (${document.versions.length})` },
  ];
  const shown = tab ?? tabs[0]?.value;
  const mark = passage && version?.id === passage.version ? passage : undefined;
  return (
    <div className="mx-auto max-w-4xl px-4 py-6">
      <nav aria-label="Breadcrumb" className="text-muted mb-1 flex gap-1.5 text-[13px]">
        <PlaceLinks project={document.project} projectName={document.project_name} />
        <span aria-hidden>/</span>
        <Link to={`/knowledge/libraries/${document.library}`} className="hover:text-ink truncate">
          {document.library_name}
        </Link>
      </nav>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="mr-auto min-w-0">
          <h1 className="text-xl font-semibold wrap-anywhere">{document.title}</h1>
          <Tags tags={document.tags} />
        </div>
        {version && can("chat.use") && (
          <Button
            onClick={() =>
              navigate(document.project ? `/projects/${document.project}` : "/", {
                state: { sources: { ...EVERYTHING, documents: [document.id] }, mode: "ask" } satisfies AskAbout,
              })
            }
          >
            <MessageSquareText className="size-4" aria-hidden />
            Ask about this
          </Button>
        )}
        <a
          href={`/api/knowledge/versions/${(version ?? document.latest).id}/file`}
          download
          className="bg-raised hover:bg-hover inline-flex h-9 items-center gap-2 rounded-lg border px-3.5 font-medium"
        >
          <Download className="size-4" aria-hidden />
          Download
        </a>
        {canEdit && <UploadButton label="New version" onFiles={(files) => uploads.add(files.slice(0, 1))} />}
        {canEdit && (
          <Menu
            trigger={
              <IconButton label="More">
                <EllipsisVertical className="size-4" />
              </IconButton>
            }
          >
            <MenuItem icon={<Pencil className="size-4" />} onSelect={() => setDialog("edit")}>
              Edit title and tags
            </MenuItem>
            {canManage && (
              <MenuItem icon={<Lock className="size-4" />} onSelect={() => setDialog("access")}>
                Who can open it
              </MenuItem>
            )}
            <MenuItem danger icon={<Trash2 className="size-4" />} onSelect={() => setDialog("delete")}>
              Delete
            </MenuItem>
          </Menu>
        )}
      </div>
      <UploadArea uploads={canEdit ? uploads : { ...uploads, add: async () => {} }}>
        {(isBusy(document.latest) || document.latest.status === "failed") && (
          <div className="mb-4 flex items-start gap-3 rounded-xl border p-3">
            <span className="text-muted">Version {document.latest.number}</span>
            <Status version={document.latest} />
            {document.latest.status === "failed" && canEdit && (
              <Button
                size="sm"
                className="ml-auto"
                onClick={() =>
                  change.mutate(
                    { path: `versions/${document.latest.id}/retry`, method: "POST" },
                    { onError: (error) => toast(errorText(error), true) },
                  )
                }
              >
                Try again
              </Button>
            )}
          </div>
        )}
        {version && version.id !== document.current_version && (
          <div className="mb-4">
            <Notice tone="warning">
              You are looking at version {version.number}. Newer answers use the latest version.{" "}
              <button type="button" className="underline" onClick={() => setVersionId(document.current_version)}>
                Show the latest
              </button>
            </Notice>
          </div>
        )}
        <div role="tablist" aria-label="Document" className="mb-4 flex gap-1 border-b">
          {tabs.map(({ value, label }) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={shown === value}
              className={cn(
                "text-muted hover:text-ink -mb-px border-b-2 border-transparent px-3 py-2",
                shown === value && "border-accent text-ink font-medium",
              )}
              onClick={() => setTab(value)}
            >
              {label}
            </button>
          ))}
        </div>
        {shown === "pages" && version?.page_count && (
          <Pages key={version.id} version={version} count={version.page_count} mark={mark} />
        )}
        {shown === "text" && version && <Text key={version.id} version={version} mark={mark} />}
        {shown === "versions" && (
          <Versions
            document={document}
            onShow={(id) => {
              setVersionId(id);
              setTab(null);
            }}
          />
        )}
      </UploadArea>
      {dialog === "edit" && <EditDialog document={document} onClose={() => setDialog(null)} />}
      {dialog === "access" && (
        <DocumentAccessDialog id={document.id} name={document.title} onClose={() => setDialog(null)} />
      )}
      {dialog === "delete" && (
        <Confirm
          title={`Delete ${document.title}?`}
          text="All of its versions disappear for everyone, and answers can no longer use them."
          action="Delete"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            change.mutate(
              { path: `documents/${document.id}`, method: "DELETE" },
              {
                onSuccess: () => navigate(`/knowledge/libraries/${document.library}`),
                onError: (error) => toast(errorText(error), true),
              },
            )
          }
        />
      )}
    </div>
  );
}

function Pages({ version, count, mark }: { version: Version; count: number; mark?: Chunk }) {
  const [page, setPage] = useState(mark?.page ?? 1);
  const go = (next: number) => Number.isInteger(next) && next >= 1 && next <= count && setPage(next);
  return (
    <>
      <div className="mb-3 flex items-center justify-center gap-2">
        <IconButton label="Previous page" disabled={page === 1} onClick={() => go(page - 1)}>
          <ChevronLeft className="size-4" />
        </IconButton>
        <label className="flex items-center gap-2">
          Page
          <input
            type="number"
            min={1}
            max={count}
            className={`${inputClass} w-20 py-1 text-center`}
            value={page}
            onChange={(e) => go(e.target.valueAsNumber)}
          />
          <span className="whitespace-nowrap">of {count}</span>
        </label>
        <IconButton label="Next page" disabled={page === count} onClick={() => go(page + 1)}>
          <ChevronRight className="size-4" />
        </IconButton>
      </div>
      <PageImage key={page} version={version.id} page={page} boxes={mark?.page === page ? mark.boxes : []} />
    </>
  );
}

function Text({ version, mark }: { version: Version; mark?: Chunk }) {
  const [around, setAround] = useState(mark?.section_position ?? 0);
  const [page, setPage] = useState(1);
  const query = useSections(version.id, page, around);
  return (
    <>
      {around > 0 && (
        <button
          type="button"
          className="text-accent mb-3 underline"
          onClick={() => {
            setAround(0);
            setPage(1);
          }}
        >
          Show from the beginning
        </button>
      )}
      <QueryState query={query}>
        {(data) => (
          <div className="space-y-5">
            {data.results.map((section) => (
              <section key={section.id}>
                {section.heading_path && section.heading_path.length > 0 && (
                  <h2 className="mb-1 font-semibold">{section.heading_path.join(" › ")}</h2>
                )}
                {mark && section.position === mark.section_position ? (
                  <MarkedText text={section.text} start={mark.start} end={mark.end} />
                ) : (
                  <MarkedText text={section.text} />
                )}
              </section>
            ))}
            <Pager page={page} data={data} onChange={setPage} />
          </div>
        )}
      </QueryState>
    </>
  );
}

function Versions({ document, onShow }: { document: DocumentDetail; onShow: (id: string) => void }) {
  const ready = document.versions.filter((v) => v.status === "ready");
  const [pair, setPair] = useState<[string, string] | null>(null);
  return (
    <div className="space-y-6">
      <ul className="divide-y rounded-xl border">
        {document.versions.map((version) => {
          const older = ready.find((v) => v.number < version.number);
          return (
            <li key={version.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3">
              <div className="mr-auto">
                <p className="font-medium">
                  Version {version.number}
                  {version.id === document.current_version && (
                    <span className="bg-accent-soft ml-2 rounded px-1.5 py-0.5 text-xs">Used for answers</span>
                  )}
                </p>
                <p className="text-muted text-[13px]">
                  {version.file_name}, {formatBytes(version.size_bytes)}, {formatDateTime(version.created_at)}
                  {version.created_by_name && ` by ${version.created_by_name}`}
                </p>
              </div>
              <Status version={version} />
              {version.status === "ready" && (
                <Button size="sm" onClick={() => onShow(version.id)}>
                  Open
                </Button>
              )}
              {version.status === "ready" && older && (
                <Button size="sm" onClick={() => setPair([version.id, older.id])}>
                  What changed since version {older.number}
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      {pair && <Changes key={pair.join()} version={pair[0]} since={pair[1]} />}
    </div>
  );
}

const KINDS = { added: "Added", removed: "Removed", changed: "Changed" };

function Changes({ version, since }: { version: string; since: string }) {
  const query = useChanges(version, since);
  return (
    <section aria-label="Changes">
      <h2 className="mb-2 font-semibold">What changed</h2>
      <QueryState query={query}>
        {(changes) =>
          changes.length === 0 ? (
            <Empty title="The text of both versions is the same" />
          ) : (
            <ol className="space-y-3">
              {changes.map((change, index) => (
                <li key={index} className="rounded-xl border p-4">
                  <p className="text-muted mb-2 text-[13px]">
                    <span className="text-ink font-medium">{KINDS[change.kind]}</span>
                    {change.heading_path.length > 0 && ` in ${change.heading_path.join(" › ")}`}
                    {(change.new_page ?? change.old_page) && `, page ${change.new_page ?? change.old_page}`}
                  </p>
                  {change.old_text && (
                    <p className="bg-danger-soft rounded-lg px-3 py-2">
                      <span className="sr-only">Before: </span>
                      <del className="decoration-danger/50">{change.old_text}</del>
                    </p>
                  )}
                  {change.new_text && (
                    <p className="bg-accent-soft mt-1 rounded-lg px-3 py-2">
                      <span className="sr-only">Now: </span>
                      {change.new_text}
                    </p>
                  )}
                </li>
              ))}
            </ol>
          )
        }
      </QueryState>
    </section>
  );
}

function EditDialog({ document, onClose }: { document: DocumentDetail; onClose: () => void }) {
  const [title, setTitle] = useState(document.title);
  const [tags, setTags] = useState((document.tags ?? []).join(", "));
  const save = useChangeKnowledge();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { title, tags: tags.split(",").filter((tag) => tag.trim()) };
    save.mutate({ path: `documents/${document.id}`, method: "PATCH", body }, { onSuccess: onClose });
  };
  return (
    <Dialog title="Edit document" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <InputField
          label="Title"
          required
          maxLength={300}
          value={title}
          error={fieldError(save.error, "title")}
          onChange={(e) => setTitle(e.target.value)}
        />
        <InputField
          label="Tags"
          hint="Separate them with commas."
          value={tags}
          error={fieldError(save.error, "tags")}
          onChange={(e) => setTags(e.target.value)}
        />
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
