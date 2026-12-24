import { useQuery } from "@tanstack/react-query";
import { FileText, X } from "lucide-react";
import { type FormEvent, useDeferredValue, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { type Run, useChangeRun } from "@/agents/queries";
import { RunList } from "@/agents/RunList";
import { api, errorText, type Schema } from "@/api/client";
import { useDocumentList, useDocuments } from "@/knowledge/queries";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Field, inputClass } from "@/ui/Field";
import { IconButton } from "@/ui/IconButton";
import { Empty, Notice, QueryState } from "@/ui/State";

import { ModelField, ProjectField } from "./ResearchPage";

const MOST = 20;

export function AnalyzePage() {
  const [params] = useSearchParams();
  const [project, setProject] = useState(params.get("project") ?? "");
  return (
    <>
      <Form key={project} project={project} onProject={setProject} />
      <section aria-labelledby="earlier" className="mt-10">
        <h2 id="earlier" className="mb-2 font-semibold">
          Your analyses
        </h2>
        <RunList filter={{ kind: "analysis" }} empty="Your analyses will be listed here" />
      </section>
    </>
  );
}

function Form({ project, onProject }: { project: string; onProject: (id: string) => void }) {
  const state = useLocation().state as { documents?: string[] } | null;
  const kinds = useQuery({ queryKey: ["analyses"], queryFn: () => api<Schema["AnalysisKind"][]>("analyses"), staleTime: Infinity });
  const [analysis, setAnalysis] = useState("summary");
  const [documents, setDocuments] = useState<string[]>(state?.documents ?? []);
  const [wish, setWish] = useState("");
  const [model, setModel] = useState<string | null>(null);
  const start = useChangeRun<Run>();
  const navigate = useNavigate();
  const checks = analysis === "requirements";
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { analysis, documents, wish, model, project: project || null };
    start.mutate({ path: "analyses", body }, { onSuccess: (run) => navigate(`/runs/${run.id}`) });
  };
  return (
    <form onSubmit={submit} className="space-y-5">
      <p className="text-muted">
        Unlike a search, this reads the documents from the first to the last page. Every line of the result names its place.
      </p>
      {start.isError && <Notice tone="danger">{errorText(start.error)}</Notice>}
      <QueryState query={kinds}>
        {(data) => (
          <fieldset>
            <legend className="mb-1.5 font-medium">What do you need?</legend>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {data.map((kind) => (
                <label
                  key={kind.code}
                  className={cn(
                    "hover:bg-hover has-focus-visible:outline-accent cursor-pointer rounded-xl border p-3 has-focus-visible:outline-2",
                    analysis === kind.code && "border-accent bg-accent-soft",
                  )}
                >
                  <input
                    type="radio"
                    name="analysis"
                    className="sr-only"
                    checked={analysis === kind.code}
                    onChange={() => setAnalysis(kind.code)}
                  />
                  <span className="block font-medium">{kind.title}</span>
                  <span className="text-muted block text-[13px]">{kind.about}</span>
                </label>
              ))}
            </div>
          </fieldset>
        )}
      </QueryState>
      <DocumentPicker
        project={project || null}
        chosen={documents}
        onChange={setDocuments}
        hint={checks ? "First the document that contains the requirements, then the ones to check." : `Up to ${MOST}.`}
      />
      <Field label="Anything to pay attention to?" hint="Leave it empty if there is nothing special.">
        {(props) => (
          <input {...props} className={inputClass} maxLength={2000} value={wish} onChange={(e) => setWish(e.target.value)} />
        )}
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <ModelField value={model} onChange={setModel} />
        <ProjectField value={project} onChange={onProject} />
      </div>
      <Button type="submit" variant="primary" busy={start.isPending} disabled={documents.length < (checks ? 2 : 1)}>
        Start the analysis
      </Button>
    </form>
  );
}

interface PickerProps {
  project: string | null;
  chosen: string[];
  hint: string;
  onChange: (ids: string[]) => void;
}

function DocumentPicker({ project, chosen, hint, onChange }: PickerProps) {
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const found = useDocuments({ search, ready: true, project });
  const names = useDocumentList(chosen);
  return (
    <fieldset>
      <legend className="font-medium">Documents</legend>
      <p className="text-muted mb-2 text-[13px]">{hint}</p>
      {chosen.length > 0 && (
        <ol aria-label="Chosen documents" className="mb-2 space-y-1">
          {chosen.map((id, index) => (
            <li key={id} className="bg-hover flex items-center gap-2 rounded-lg py-0.5 pr-1 pl-3">
              <span className="text-muted tabular-nums">{index + 1}</span>
              <span className="min-w-0 flex-1 truncate">{names[index]?.data?.title ?? "…"}</span>
              <IconButton label={`Remove ${names[index]?.data?.title ?? "document"}`} onClick={() => onChange(chosen.filter((d) => d !== id))}>
                <X className="size-4" />
              </IconButton>
            </li>
          ))}
        </ol>
      )}
      <input
        type="search"
        aria-label="Find a document"
        placeholder="Find a document"
        className={`${inputClass} mb-2`}
        value={text}
        onChange={(e) => setText(e.target.value)}
        // Enter here means the search, not the start of the analysis.
        onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
      />
      <div className="max-h-64 overflow-y-auto rounded-lg border">
        <QueryState query={found}>
          {(data) => {
            const left = data.results.filter((document) => !chosen.includes(document.id));
            if (left.length === 0) return <Empty title={search ? "Nothing matches" : "No other document"} />;
            return (
              <ul className="divide-y">
                {left.map((document) => (
                  <li key={document.id}>
                    <button
                      type="button"
                      disabled={chosen.length >= MOST}
                      className="hover:bg-hover flex w-full items-center gap-2.5 px-3 py-2 text-left disabled:opacity-50"
                      onClick={() => onChange([...chosen, document.id])}
                    >
                      <FileText className="text-muted size-4 shrink-0" aria-hidden />
                      <span className="min-w-0 flex-1 truncate">{document.title}</span>
                      <span className="text-muted max-w-32 truncate text-[13px]">{document.library_name}</span>
                    </button>
                  </li>
                ))}
              </ul>
            );
          }}
        </QueryState>
      </div>
      {found.data?.next && <p className="text-muted mt-1.5 text-[13px]">There are more. Type a part of the title.</p>}
    </fieldset>
  );
}
