import { FileText, Plus, RotateCcw, Square, Trash2, X } from "lucide-react";
import { type FormEvent, lazy, Suspense, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { errorText, type Schema } from "@/api/client";
import { useCan } from "@/auth/session";
import { Markdown } from "@/chat/Markdown";
import { Button } from "@/ui/Button";
import { Confirm, Dialog } from "@/ui/Dialog";
import { inputClass, InputField } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Loading, Notice, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { ApprovalCard } from "./ApprovalCard";
import { isWorking, type Run, type RunBrief, useChangeRun, useRun } from "./queries";
import { statusOf } from "./RunInChat";
import { RunState } from "./RunList";
import { Steps } from "./Steps";

const WorkflowMap = lazy(() => import("@/workflows/WorkflowMap"));

const KINDS: Record<Run["kind"], { label: string; back: string; to: string }> = {
  agent: { label: "Work of an agent", back: "Home", to: "/" },
  research: { label: "Research", back: "Research", to: "/research" },
  finding: { label: "One question of a research", back: "Research", to: "/research" },
  analysis: { label: "Analysis of documents", back: "Analyze documents", to: "/research/analyze" },
  workflow: { label: "Workflow", back: "Workflows", to: "/workflows" },
};

export function RunPage() {
  const { id = "" } = useParams();
  return <QueryState query={useRun(id)}>{(run) => <Shown key={run.id} run={run} />}</QueryState>;
}

function Shown({ run }: { run: Run }) {
  const kind = KINDS[run.kind];
  const active = isWorking(run);
  const title = run.kind === "research" ? run.goal : run.title;
  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
      <header>
        <nav aria-label="Breadcrumb" className="text-muted mb-1 text-[13px]">
          {run.conversation ? (
            <Link to={`/c/${run.conversation}`} className="hover:text-ink">
              Back to the chat
            </Link>
          ) : (
            <Link to={kind.to} className="hover:text-ink">
              {kind.back}
            </Link>
          )}
        </nav>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="min-w-0 flex-1 text-xl font-semibold wrap-anywhere">{title}</h1>
          <Actions run={run} active={active} />
        </div>
        <p className="text-muted mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px]">
          <RunState run={run} />
          <span>{formatDateTime(run.created_at)}</span>
          {run.model_name && <span>{run.model_name}</span>}
          {run.project && <Link to={`/projects/${run.project}`}>{run.project_name}</Link>}
        </p>
      </header>
      {run.error && <Notice tone="danger">{run.error}</Notice>}
      {run.approvals.map((approval) => (
        <ApprovalCard key={approval.id} approval={approval} />
      ))}
      {run.waiting_for === "plan" ? <Plan run={run} /> : <Parts run={run} />}
      {run.graph && (
        <Suspense fallback={<Loading />}>
          <WorkflowMap graph={run.graph} nodes={run.nodes} />
        </Suspense>
      )}
      <Points title="The sources contradict each other" items={run.contradictions} />
      <Points title="What the sources do not answer" items={run.gaps} />
      <Steps run={run} />
      {active && run.waiting_for !== "plan" && (
        <div aria-busy="true">
          {run.partial && <Markdown text={run.partial} />}
          <p role="status" className="text-muted mt-2 flex items-center gap-2 text-[13px]">
            <span className="bg-accent size-2 animate-pulse rounded-full" aria-hidden />
            {statusOf(run)}
          </p>
        </div>
      )}
      {!active && (run.artifact || run.result) && <Result run={run} />}
    </div>
  );
}

function Actions({ run, active }: { run: Run; active: boolean }) {
  const change = useChangeRun<unknown>();
  const toast = useToast();
  const navigate = useNavigate();
  const [removing, setRemoving] = useState(false);
  const failed = { onError: (error: unknown) => toast(errorText(error), true) };
  if (active) {
    return (
      <Button size="sm" busy={change.isPending} onClick={() => change.mutate({ path: `runs/${run.id}/cancel` }, failed)}>
        <Square className="size-3.5" aria-hidden />
        Cancel
      </Button>
    );
  }
  if (run.conversation || run.kind === "finding") return null;
  return (
    <div className="flex items-center gap-1">
      {run.status !== "done" && (
        <Button size="sm" busy={change.isPending} onClick={() => change.mutate({ path: `runs/${run.id}/retry` }, failed)}>
          <RotateCcw className="size-3.5" aria-hidden />
          Go on from where it stopped
        </Button>
      )}
      <IconButton label="Remove from this list" onClick={() => setRemoving(true)}>
        <Trash2 className="size-4" />
      </IconButton>
      {removing && (
        <Confirm
          title="Remove this from your list?"
          text="Its steps and findings are erased. What it made, such as a report, stays."
          action="Remove"
          busy={change.isPending}
          onClose={() => setRemoving(false)}
          onConfirm={() =>
            change.mutate({ path: `runs/${run.id}`, method: "DELETE" }, { ...failed, onSuccess: () => navigate(KINDS[run.kind].to) })
          }
        />
      )}
    </div>
  );
}

/** The questions that a research wants to answer. The person can change them before the work begins. */
function Plan({ run }: { run: Run }) {
  const [questions, setQuestions] = useState(run.questions);
  const change = useChangeRun();
  const filled = questions.map((q) => q.trim()).filter(Boolean);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    change.mutate({ path: `runs/${run.id}/plan`, body: { questions: filled } });
  };
  return (
    <form onSubmit={submit} className="border-accent space-y-3 rounded-xl border p-4">
      <div>
        <h2 className="font-semibold">Is this the right plan?</h2>
        <p className="text-muted">One agent works on each question. Change, add or remove what you like.</p>
      </div>
      {change.isError && <Notice tone="danger">{errorText(change.error)}</Notice>}
      <ol className="space-y-2">
        {questions.map((question, index) => (
          <li key={index} className="flex items-center gap-2">
            <span className="text-muted w-5 text-right tabular-nums">{index + 1}</span>
            <input
              aria-label={`Question ${index + 1}`}
              className={inputClass}
              maxLength={400}
              value={question}
              onChange={(e) => setQuestions(questions.map((q, i) => (i === index ? e.target.value : q)))}
            />
            <IconButton label={`Remove question ${index + 1}`} onClick={() => setQuestions(questions.filter((_, i) => i !== index))}>
              <X className="size-4" />
            </IconButton>
          </li>
        ))}
      </ol>
      <div className="flex justify-between">
        <Button size="sm" disabled={questions.length >= 10} onClick={() => setQuestions([...questions, ""])}>
          <Plus className="size-4" aria-hidden />
          Add a question
        </Button>
        <Button type="submit" variant="primary" disabled={filled.length === 0} busy={change.isPending}>
          Start the research
        </Button>
      </div>
    </form>
  );
}

const CONFIDENCE = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
  none: "No answer in the sources",
};

function Parts({ run }: { run: Run }) {
  if (run.parts.length === 0 || run.graph) return null;
  return (
    <section aria-label="Questions" className="rounded-xl border">
      <ol className="divide-y">
        {run.parts.map((part) => (
          <Part key={part.id} part={part} />
        ))}
      </ol>
    </section>
  );
}

function Part({ part }: { part: RunBrief }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="px-3 py-2.5">
      <button
        type="button"
        aria-expanded={open}
        disabled={part.status !== "done"}
        className="flex w-full items-start justify-between gap-3 text-left"
        onClick={() => setOpen(!open)}
      >
        <span className="min-w-0">
          <span className="block font-medium wrap-anywhere">{part.title}</span>
          {part.confidence && <span className="text-muted block text-[13px]">{CONFIDENCE[part.confidence as keyof typeof CONFIDENCE]}</span>}
        </span>
        <span className="shrink-0 text-[13px]">
          <RunState run={part} />
        </span>
      </button>
      {part.error && <p className="text-danger mt-1 text-[13px]">{part.error}</p>}
      {open && <Finding id={part.id} />}
    </li>
  );
}

function Finding({ id }: { id: string }) {
  return (
    <div className="mt-2 border-l pl-3">
      <QueryState query={useRun(id)}>
        {(run) => (run.result ? <Markdown text={run.result} /> : <p className="text-muted">The sources say nothing about this.</p>)}
      </QueryState>
    </div>
  );
}

function Points({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <section aria-label={title}>
      <h2 className="mb-1 font-semibold">{title}</h2>
      <ul className="list-disc space-y-1 pl-5">
        {items.map((item) => (
          <li key={item} className="wrap-anywhere">
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Result({ run }: { run: Run }) {
  const [collecting, setCollecting] = useState(false);
  const canCollect = useCan()("knowledge.use") && run.kind === "research" && run.status === "done";
  return (
    <section aria-label="Result" className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {run.artifact && (
          <Link
            to={`/artifacts/${run.artifact.id}`}
            className="bg-accent text-accent-ink inline-flex h-9 items-center gap-2 rounded-lg px-3.5 font-medium hover:opacity-90"
          >
            <FileText className="size-4" aria-hidden />
            Open as a document
          </Link>
        )}
        {canCollect && <Button onClick={() => setCollecting(true)}>Collect its sources in a notebook</Button>}
      </div>
      {run.result && (
        <div className="rounded-xl border p-4">
          <Markdown text={run.result} />
        </div>
      )}
      {collecting && <NotebookDialog run={run} onClose={() => setCollecting(false)} />}
    </section>
  );
}

function NotebookDialog({ run, onClose }: { run: Run; onClose: () => void }) {
  const [name, setName] = useState(run.title.slice(0, 120));
  const change = useChangeRun<Schema["NotebookMade"]>();
  const toast = useToast();
  const navigate = useNavigate();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    change.mutate(
      { path: `runs/${run.id}/notebook`, body: { name } },
      {
        onSuccess: ({ library, documents }) => {
          toast(documents === 1 ? "One document was copied." : `${documents} documents were copied.`);
          navigate(`/knowledge/libraries/${library}`);
        },
      },
    );
  };
  return (
    <Dialog title="Collect the sources" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {change.isError && <Notice tone="danger">{errorText(change.error)}</Notice>}
        <p className="text-muted">
          The documents that this research read are copied into a new {run.project ? "notebook of the project" : "library of yours"}.
        </p>
        <InputField label="Name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={change.isPending}>
            Collect
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
