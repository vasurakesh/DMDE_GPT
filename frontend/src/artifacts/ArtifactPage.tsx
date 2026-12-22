import { Copy, Download as DownloadIcon, EllipsisVertical, FileDown, FolderInput, History, Link as LinkIcon, RotateCcw, Trash2 } from "lucide-react";
import { type ComponentType, lazy, Suspense, useCallback, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { api, errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Confirm } from "@/ui/Dialog";
import { ErrorBoundary } from "@/ui/ErrorBoundary";
import { formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Menu, MenuItem } from "@/ui/Menu";
import { Loading, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import type { Download, EditorProps } from "./editor";
import { JobProgress } from "./JobProgress";
import { KINDS, LEARNING_KINDS } from "./kinds";
import { MoveToProject } from "./MoveToProject";
import {
  type Artifact,
  downloadFrom,
  type Job,
  type Kind,
  loadVersion,
  type SaveState,
  useArtifact,
  useChangeArtifact,
  useJob,
  useRefreshArtifacts,
  useSaving,
} from "./queries";
import { VersionsPanel } from "./VersionsPanel";

// Each editor is a file of its own, because some are large and nobody needs all of them.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const EDITORS: Record<Kind, ComponentType<EditorProps<any>>> = {
  document: lazy(() => import("./document/DocumentEditor")),
  slides: lazy(() => import("./slides/SlidesEditor")),
  sheet: lazy(() => import("./sheet/SheetEditor")),
  whiteboard: lazy(() => import("./whiteboard/WhiteboardEditor")),
  dashboard: lazy(() => import("./dashboard/DashboardEditor")),
  app: lazy(() => import("./app/AppEditor")),
  cards: lazy(() => import("@/learning/CardsEditor")),
  quiz: lazy(() => import("@/learning/QuizEditor")),
};

export function ArtifactPage() {
  const { id = "" } = useParams();
  const query = useArtifact(id);
  // After a restore everything begins again from what the server has.
  const [round, setRound] = useState(0);
  const reload = async () => {
    await query.refetch();
    setRound((old) => old + 1);
  };
  return (
    <QueryState key={id} query={query}>
      {(artifact) => <Opened key={round} artifact={artifact} onReload={reload} />}
    </QueryState>
  );
}

const STATES: Record<SaveState, string> = {
  saved: "Saved",
  changed: "Not saved yet",
  saving: "Saving…",
  failed: "Not saved",
  conflict: "Not saved",
};

interface OpenVersion {
  number: number;
  created_at: string;
  content: unknown;
}

function Opened({ artifact, onReload }: { artifact: Artifact; onReload: () => Promise<void> }) {
  const saving = useSaving(artifact.id, artifact.revision);
  const [title, setTitle] = useState(artifact.title);
  const name = useRef(artifact.title);
  const [versions, setVersions] = useState(false);
  const [old, setOld] = useState<OpenVersion | null>(null);
  const [dialog, setDialog] = useState<"delete" | "move" | null>(null);
  const [downloads, setDownloads] = useState<Download[]>([]);
  // What the editor began with. Showing an old version and coming back continues from the newest.
  const [content, setContent] = useState(artifact.content);
  const change = useChangeArtifact();
  const refresh = useRefreshArtifacts();
  const navigate = useNavigate();
  const toast = useToast();
  const canUse = useCan()("artifacts.use");
  const making = useJob((job: Job) => downloadFrom(`/api/studio/jobs/${job.id}/file`));
  const { label, plural, Icon, formats } = KINDS[artifact.kind];
  const Editor = EDITORS[artifact.kind];
  const base = LEARNING_KINDS.includes(artifact.kind) ? "/learning" : "/artifacts";
  const home = artifact.project ? `/projects/${artifact.project}/artifacts` : base;
  const fail = (error: unknown) => toast(errorText(error), true);

  const { change: onEdit, flush } = saving;
  const onChange = useCallback((read: () => unknown) => onEdit(read), [onEdit]);
  const onDownloads = useCallback((list: Download[]) => setDownloads(list), []);

  const rename = () => {
    const next = title.trim();
    if (!next) return setTitle(name.current);
    if (next !== name.current) {
      change.mutate({ path: `artifacts/${artifact.id}`, method: "PATCH", body: { title: next } }, { onError: fail });
      name.current = next;
    }
  };
  const openVersion = async (number: number | null) => {
    try {
      if (!old) {
        await flush();
        // The editor goes away while an old version is on the screen.
        setContent((await api<Artifact>(`artifacts/${artifact.id}`)).content);
      }
      setOld(number === null ? null : await loadVersion(artifact.id, number));
    } catch (error) {
      fail(error);
    }
  };
  const restore = async (number: number) => {
    try {
      const body = { revision: saving.revision() };
      await api(`artifacts/${artifact.id}/versions/${number}/restore`, "POST", body);
      refresh();
      await onReload();
      toast(`Version ${number} is back. What was there before stays in the list.`);
    } catch (error) {
      fail(error);
    }
  };
  const make = (format: string) =>
    making.start(async () => {
      if (!(await flush())) throw new Error("The last changes could not be saved, so no file was made.");
      return api<Job>(`artifacts/${artifact.id}/export`, "POST", { format, version: old?.number });
    });
  const copy = async () => {
    await flush();
    change.mutate(
      { path: `artifacts/${artifact.id}/copy`, method: "POST" },
      { onSuccess: (made) => navigate(`/artifacts/${made.id}`), onError: fail },
    );
  };
  const share = async () => {
    await navigator.clipboard.writeText(`${location.origin}/artifacts/${artifact.id}`);
    toast("The link is copied. It works for the members of the project.");
  };
  const keepMine = async () => {
    const body = { kind: artifact.kind, title: `${title.slice(0, 180)} (my changes)`, content: saving.unsaved() };
    change.mutate(
      { path: "artifacts", method: "POST", body },
      { onSuccess: (made) => navigate(`/artifacts/${made.id}`), onError: fail },
    );
  };
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b px-3 py-2">
        <Icon className="text-accent size-4.5 shrink-0" aria-hidden />
        <div className="mr-auto min-w-40 flex-1">
          <nav aria-label="Breadcrumb" className="text-muted text-xs">
            <Link to={home} className="hover:text-ink">
              {artifact.project ? artifact.project_name : plural}
            </Link>
          </nav>
          <input
            aria-label="Title"
            className="hover:bg-hover focus:bg-hover -ml-1 w-full truncate rounded bg-transparent px-1 font-semibold outline-none"
            maxLength={200}
            readOnly={!artifact.can_edit}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onBlur={rename}
            onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
          />
        </div>
        {artifact.can_edit ? (
          <span
            role="status"
            className={cn("text-[13px]", saving.state === "failed" || saving.state === "conflict" ? "text-danger" : "text-muted")}
          >
            {STATES[saving.state]}
          </span>
        ) : (
          <span className="text-muted text-[13px]">You can look at this, but not change it</span>
        )}
        <Button size="sm" variant="ghost" aria-pressed={versions} onClick={() => setVersions(!versions)}>
          <History className="size-4" aria-hidden />
          <span className="max-sm:sr-only">Versions</span>
        </Button>
        <Menu
          trigger={
            <Button size="sm">
              <DownloadIcon className="size-4" aria-hidden />
              <span className="max-sm:sr-only">Download</span>
            </Button>
          }
        >
          {formats.map((format) => (
            <MenuItem key={format.value} onSelect={() => void make(format.value)}>
              {format.label}
            </MenuItem>
          ))}
          {downloads.map((download) => (
            <MenuItem key={download.label} onSelect={() => void Promise.resolve(download.run()).catch(fail)}>
              {download.label}
            </MenuItem>
          ))}
        </Menu>
        <Menu
          trigger={
            <IconButton label="More">
              <EllipsisVertical className="size-4" />
            </IconButton>
          }
        >
          {canUse && (
            <MenuItem icon={<Copy className="size-4" />} onSelect={() => void copy()}>
              Make a copy
            </MenuItem>
          )}
          {artifact.project && (
            <MenuItem icon={<LinkIcon className="size-4" />} onSelect={() => void share()}>
              Copy the link for members
            </MenuItem>
          )}
          {artifact.original && (
            <MenuItem
              icon={<FileDown className="size-4" />}
              onSelect={() => downloadFrom(`/api/artifacts/${artifact.id}/files/${artifact.original}`)}
            >
              Download the original file
            </MenuItem>
          )}
          {artifact.is_owner && artifact.can_edit && (
            <MenuItem icon={<FolderInput className="size-4" />} onSelect={() => setDialog("move")}>
              Move to a project
            </MenuItem>
          )}
          {artifact.can_edit && (
            <MenuItem danger icon={<Trash2 className="size-4" />} onSelect={() => setDialog("delete")}>
              Delete
            </MenuItem>
          )}
        </Menu>
      </div>
      {(making.busy || making.error) && (
        <div className="border-b px-3 py-2">
          <JobProgress work={making} />
        </div>
      )}
      {saving.state === "conflict" && (
        <div role="alert" className="bg-warning-soft text-warning flex flex-wrap items-center gap-2 border-b px-3 py-2">
          <span className="mr-auto">{saving.error} Your last changes are only on this page.</span>
          <Button size="sm" onClick={() => void keepMine()}>
            Save mine as a copy
          </Button>
          <Button size="sm" onClick={() => void onReload()}>
            Open the newest
          </Button>
        </div>
      )}
      {saving.state === "failed" && (
        <div role="alert" className="bg-danger-soft text-danger flex items-center gap-2 border-b px-3 py-2">
          <span className="mr-auto">{saving.error}</span>
          <Button size="sm" onClick={() => void flush()}>
            Try again
          </Button>
        </div>
      )}
      {old && (
        <div role="status" className="bg-accent-soft flex flex-wrap items-center gap-2 border-b px-3 py-2">
          <span className="mr-auto">
            Version {old.number} from {formatDateTime(old.created_at)}
          </span>
          <Button size="sm" onClick={() => void openVersion(null)}>
            Back to now
          </Button>
          {artifact.can_edit && (
            <Button size="sm" variant="primary" onClick={() => void restore(old.number)}>
              <RotateCcw className="size-4" aria-hidden />
              Restore this version
            </Button>
          )}
        </div>
      )}
      <div className="relative flex min-h-0 flex-1">
        <div className="min-w-0 flex-1" aria-label={label} role="region">
          <ErrorBoundary text="The editor stopped because of an error. What was saved is safe.">
            <Suspense fallback={<Loading />}>
              <Editor
                key={old ? `version-${old.number}` : "now"}
                artifact={artifact}
                content={old ? old.content : content}
                canEdit={artifact.can_edit && !old && saving.state !== "conflict"}
                onChange={onChange}
                onDownloads={onDownloads}
              />
            </Suspense>
          </ErrorBoundary>
        </div>
        {versions && (
          <VersionsPanel
            artifact={artifact.id}
            canEdit={artifact.can_edit && !old}
            open={old?.number ?? null}
            flush={flush}
            onOpen={(number) => void openVersion(number)}
            onClose={() => setVersions(false)}
          />
        )}
      </div>
      {dialog === "move" && (
        <MoveToProject
          artifact={artifact}
          onClose={() => setDialog(null)}
          onMoved={() => {
            setDialog(null);
            void flush().then(onReload);
          }}
        />
      )}
      {dialog === "delete" && (
        <Confirm
          title={`Delete ${title}?`}
          text={artifact.project ? "It disappears for every member of the project." : "It disappears with all of its versions."}
          action="Delete"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            change.mutate(
              { path: `artifacts/${artifact.id}`, method: "DELETE" },
              { onSuccess: () => navigate(home), onError: fail },
            )
          }
        />
      )}
    </div>
  );
}
