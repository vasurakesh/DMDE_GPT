import { FileUp, Plus } from "lucide-react";
import { useDeferredValue, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { api, errorText } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";

import { CreateDialog } from "./CreateDialog";
import { JobProgress } from "./JobProgress";
import { IMPORT_ACCEPT, KINDS, STUDIO_KINDS } from "./kinds";
import { type Artifact, type Job, type Kind, useArtifacts, useJob, useRefreshArtifacts } from "./queries";

export function ArtifactsPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-6">
      <h1 className="text-xl font-semibold">Artifacts</h1>
      <p className="text-muted mb-4">Documents, presentations and more, made by you or with an AI model.</p>
      <ArtifactList kinds={STUDIO_KINDS} canEdit />
    </div>
  );
}

interface Props {
  kinds: Kind[];
  project?: string;
  canEdit: boolean;
}

export function ArtifactList({ kinds, project, canEdit }: Props) {
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const search = useDeferredValue(text.trim());
  const only = kinds.find((kind) => kind === params.get("kind"));
  const query = useArtifacts({ kinds: only ? [only] : kinds, project, search, page });
  const allowed = useCan()("artifacts.use") && canEdit;
  const show = (kind?: Kind) => {
    setPage(1);
    setParams(kind ? { kind } : {}, { replace: true });
  };
  const filter = "rounded-lg px-2.5 py-1 whitespace-nowrap hover:bg-hover";
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <input
          type="search"
          aria-label="Find by title"
          placeholder="Find by title"
          className={`${inputClass} mr-auto max-w-xs`}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setPage(1);
          }}
        />
        {allowed && <OpenFile project={project} />}
        {allowed && (
          <Button variant="primary" onClick={() => setCreating(true)}>
            <Plus className="size-4" aria-hidden />
            New
          </Button>
        )}
      </div>
      <div role="group" aria-label="Show" className="mb-3 flex gap-1 overflow-x-auto">
        <button type="button" aria-pressed={!only} className={cn(filter, !only && "bg-hover font-medium")} onClick={() => show()}>
          All
        </button>
        {kinds.map((kind) => (
          <button
            key={kind}
            type="button"
            aria-pressed={only === kind}
            className={cn(filter, only === kind && "bg-hover font-medium")}
            onClick={() => show(kind)}
          >
            {KINDS[kind].plural}
          </button>
        ))}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <div className="rounded-xl border border-dashed">
              <Empty title={search ? "Nothing matches" : "Nothing here yet"}>
                {!search && allowed && "Describe what you need, start empty, or open a file from Office."}
              </Empty>
            </div>
          ) : (
            <>
              <ul aria-label="Artifacts" className="divide-y rounded-xl border">
                {data.results.map((artifact) => {
                  const { Icon, label } = KINDS[artifact.kind];
                  return (
                    <li key={artifact.id}>
                      <Link to={`/artifacts/${artifact.id}`} className="hover:bg-hover flex items-center gap-3 px-3 py-3">
                        <Icon className="text-accent size-4.5 shrink-0" aria-hidden />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium">{artifact.title}</span>
                          <span className="text-muted block truncate text-[13px]">
                            {label}
                            {!project && artifact.project_name && ` in ${artifact.project_name}`}
                            {project && `, made by ${artifact.owner_name}`}
                          </span>
                        </span>
                        <span className="text-muted shrink-0 text-[13px]">{formatDateTime(artifact.changed_at)}</span>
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
      {creating && <CreateDialog kinds={kinds} first={only} project={project} onClose={() => setCreating(false)} />}
    </>
  );
}

/** Opens a file from Office for editing. A whiteboard file is read here, the rest on the server. */
function OpenFile({ project }: { project?: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const refresh = useRefreshArtifacts();
  const work = useJob((job: Job) => {
    refresh();
    navigate(`/artifacts/${job.result!.artifact}`);
  });
  const open = async (file: File) => {
    setError("");
    if (!file.name.endsWith(".excalidraw")) {
      const more = project ? { project } : undefined;
      return work.start(() => upload<Job>("artifacts/import", file, () => {}, more));
    }
    try {
      const { elements, files } = JSON.parse(await file.text());
      const body = { kind: "whiteboard", title: file.name.replace(/\.excalidraw$/, ""), project, content: { elements, files } };
      const made = await api<Artifact>("artifacts", "POST", body);
      refresh();
      navigate(`/artifacts/${made.id}`);
    } catch (problem) {
      setError(problem instanceof SyntaxError ? "This file could not be read. It may be damaged." : errorText(problem));
    }
  };
  return (
    <>
      <Button busy={work.busy} onClick={() => input.current?.click()}>
        <FileUp className="size-4" aria-hidden />
        Open a file
      </Button>
      <input
        ref={input}
        type="file"
        hidden
        aria-label="File to open"
        accept={IMPORT_ACCEPT}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void open(file);
        }}
      />
      {(work.busy || work.error || error) && (
        <div className="order-last w-full">
          {error ? <Notice tone="danger">{error}</Notice> : <JobProgress work={work} />}
        </div>
      )}
    </>
  );
}
