import { BookOpen, Sparkles } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";

import { api, errorText } from "@/api/client";
import { SourceBar, SourceDialog } from "@/chat/SourceBar";
import { useAvailableModels } from "@/chat/queries";
import { type Sources, useSourceChoice } from "@/chat/sources";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Dialog } from "@/ui/Dialog";
import { Field, inputClass, SelectField } from "@/ui/Field";
import { Notice } from "@/ui/State";

import { JobProgress } from "./JobProgress";
import { DIAGRAMS, KINDS, LEARNING_KINDS, LEVELS, STUDIO_KINDS } from "./kinds";
import { type Artifact, type GenerateOptions, type Job, type Kind, useArtifacts, useChangeArtifact, useJob, useRefreshArtifacts } from "./queries";
import { useSlideOptions } from "./slides/options";

interface Props {
  /** Those to choose from. */
  kinds?: Kind[];
  first?: Kind;
  project?: string | null;
  sources?: Sources | null;
  options?: GenerateOptions;
  onClose: () => void;
}

export function CreateDialog({ kinds = STUDIO_KINDS, first, project = null, sources: given, options: chosen = {}, onClose }: Props) {
  const [kind, setKind] = useState<Kind>(first ?? kinds[0]!);
  const [prompt, setPrompt] = useState("");
  const [options, setOptions] = useState<GenerateOptions>(chosen);
  const [model, setModel] = useState("");
  const [choosing, setChoosing] = useState(false);
  const sources = useSourceChoice(given, "ask", project);
  const models = useAvailableModels();
  const create = useChangeArtifact();
  const refresh = useRefreshArtifacts();
  const navigate = useNavigate();
  const work = useJob((job: Job) => {
    refresh();
    navigate(`/artifacts/${job.result!.artifact}`);
    onClose();
  });
  const { label, example } = KINDS[kind];
  const isLearning = LEARNING_KINDS.includes(kind);
  // With documents there is enough to go by, so the request can stay short.
  const request = prompt.trim() || (sources.value && isLearning ? "The most important content of the documents" : "");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { kind, prompt: request, project, options, sources: sources.value, model: model || null };
    void work.start(() => api<Job>("artifacts/generate", "POST", body));
  };
  const empty = () =>
    create.mutate(
      { path: "artifacts", method: "POST", body: { kind, title: `New ${label.toLowerCase()}`, project } },
      {
        onSuccess: (made: Artifact) => {
          navigate(`/artifacts/${made.id}`);
          onClose();
        },
      },
    );
  const choose = (next: Kind) => {
    setKind(next);
    setOptions({});
  };
  return (
    <Dialog title={kinds.length === 1 ? `New ${label.toLowerCase()}` : "New"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {kinds.length > 1 && (
          <div role="radiogroup" aria-label="What to make" className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {kinds.map((one) => {
              const { Icon, label: name } = KINDS[one];
              return (
                <button
                  key={one}
                  type="button"
                  role="radio"
                  aria-checked={one === kind}
                  disabled={work.busy}
                  className={cn(
                    "hover:bg-hover flex items-center gap-2 rounded-lg border px-3 py-2 text-left",
                    one === kind && "border-accent bg-accent-soft hover:bg-accent-soft",
                  )}
                  onClick={() => choose(one)}
                >
                  <Icon className="text-accent size-4 shrink-0" aria-hidden />
                  {name}
                </button>
              );
            })}
          </div>
        )}
        <Field label="What should it be about?" hint={`For example: ${example}`}>
          {(props) => (
            <textarea
              {...props}
              autoFocus
              rows={4}
              maxLength={20_000}
              className={inputClass}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
            />
          )}
        </Field>
        <KindOptions kind={kind} project={project} value={options} onChange={setOptions} />
        {sources.allowed && !options.sheet && (
          <div>
            <SourceBar choice={{ ...sources, canCompare: false }} />
            <Button size="sm" variant="ghost" onClick={() => setChoosing(true)}>
              <BookOpen className="size-4" aria-hidden />
              {sources.value ? "Change the documents" : "Work from documents"}
            </Button>
          </div>
        )}
        {(models.data?.length ?? 0) > 1 && (
          <SelectField label="AI model" value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="">{project ? "The one of the project" : "The usual one"}</option>
            {models.data!.map((one) => (
              <option key={one.id} value={one.id}>
                {one.display_name}
              </option>
            ))}
          </SelectField>
        )}
        <JobProgress work={work} />
        {create.isError && <Notice tone="danger">{errorText(create.error)}</Notice>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button onClick={empty} busy={create.isPending} disabled={work.busy}>
            Start empty
          </Button>
          <Button
            type="submit"
            variant="primary"
            busy={work.busy}
            disabled={!request || !sources.isReady || models.data?.length === 0}
          >
            {!work.busy && <Sparkles className="size-4" aria-hidden />}
            Create with AI
          </Button>
        </div>
        {models.data?.length === 0 && <p className="text-muted text-[13px]">No AI model has been set up yet.</p>}
      </form>
      {choosing && <SourceDialog choice={sources} onClose={() => setChoosing(false)} />}
    </Dialog>
  );
}

const STYLES = [
  ["", "Any"],
  ["report", "Report"],
  ["memo", "Memo"],
  ["letter", "Letter"],
  ["minutes", "Minutes of a meeting"],
  ["summary", "Summary"],
  ["study_guide", "Study guide"],
] as const;

interface OptionProps {
  kind: Kind;
  project: string | null;
  value: GenerateOptions;
  onChange: (value: GenerateOptions) => void;
}

function KindOptions({ kind, project, value, onChange }: OptionProps) {
  const set = (values: Partial<GenerateOptions>) => onChange({ ...value, ...values });
  const pick = <K extends keyof GenerateOptions>(
    label: string,
    name: K,
    choices: readonly (readonly [string, string])[],
    first: string,
  ) => (
    <SelectField
      label={label}
      value={String(value[name] ?? first)}
      onChange={(e) => set({ [name]: e.target.value } as Partial<GenerateOptions>)}
    >
      {choices.map(([id, text]) => (
        <option key={id} value={id}>
          {text}
        </option>
      ))}
    </SelectField>
  );
  const count = (label: string, first: number, choices: number[]) => (
    <SelectField label={label} value={value.count ?? first} onChange={(e) => set({ count: Number(e.target.value) })}>
      {choices.map((n) => (
        <option key={n}>{n}</option>
      ))}
    </SelectField>
  );
  const row = "grid gap-3 sm:grid-cols-2";
  if (kind === "document") {
    const lengths = [
      ["short", "Short, one page"],
      ["medium", "Medium, two to three pages"],
      ["long", "Long, written section by section"],
    ] as const;
    return (
      <div className={row}>
        {pick("Type", "style", STYLES, "")}
        {pick("Length", "length", lengths, "medium")}
      </div>
    );
  }
  if (kind === "slides") {
    return (
      <div className={row}>
        {count("Number of slides", 8, [4, 6, 8, 10, 12, 16, 20])}
        <ThemeChoice value={value.theme} onChange={(theme) => set({ theme })} />
      </div>
    );
  }
  if (kind === "whiteboard") return pick("Type of diagram", "diagram", DIAGRAMS, "flowchart");
  if (kind === "cards") return count("Number of cards", 15, [5, 10, 15, 20, 30]);
  if (kind === "quiz") {
    return (
      <div className={row}>
        {count("Number of questions", 10, [5, 10, 15, 20, 30])}
        {pick("Difficulty", "difficulty", LEVELS, "")}
      </div>
    );
  }
  if (kind === "dashboard") {
    return <SheetChoice project={project} value={value.sheet} onChange={(sheet) => set({ sheet })} />;
  }
  return null;
}

function ThemeChoice({ value, onChange }: { value?: string; onChange: (id: GenerateOptions["theme"]) => void }) {
  const query = useSlideOptions();
  return (
    <SelectField label="Look" value={value ?? "clear"} onChange={(e) => onChange(e.target.value as GenerateOptions["theme"])}>
      {(query.data?.themes ?? []).map((theme) => (
        <option key={theme.id} value={theme.id}>
          {theme.name}
        </option>
      ))}
    </SelectField>
  );
}

function SheetChoice({ project, value, onChange }: { project: string | null; value?: string; onChange: (id?: string) => void }) {
  const query = useArtifacts({ kinds: ["sheet"], project });
  return (
    <SelectField
      label="Figures from"
      hint="A spreadsheet gives exact figures. Without one, the model collects them from your text or the documents."
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value || undefined)}
    >
      <option value="">My text or documents</option>
      {(query.data?.results ?? []).map((sheet) => (
        <option key={sheet.id} value={sheet.id}>
          {sheet.title}
        </option>
      ))}
    </SelectField>
  );
}
