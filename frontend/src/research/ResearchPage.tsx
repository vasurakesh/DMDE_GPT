import { BookOpen } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, Outlet, useNavigate, useSearchParams } from "react-router";

import { type Run, useChangeRun } from "@/agents/queries";
import { RunList } from "@/agents/RunList";
import { errorText } from "@/api/client";
import { useCan, useMe } from "@/auth/session";
import { useAvailableModels } from "@/chat/queries";
import { SourceBar, SourceDialog } from "@/chat/SourceBar";
import { EVERYTHING, useSourceChoice } from "@/chat/sources";
import { useProjects } from "@/projects/queries";
import { Button } from "@/ui/Button";
import { Field, inputClass, SelectField } from "@/ui/Field";
import { Empty, Notice } from "@/ui/State";
import { Tabs } from "@/ui/Tabs";

export function ResearchLayout() {
  const can = useCan();
  if (!can("agents.use") || !can("knowledge.read")) return <Empty title="Your account cannot use the Research Studio." />;
  return (
    <div className="mx-auto max-w-4xl px-4 py-6">
      <h1 className="mb-3 text-xl font-semibold">Research Studio</h1>
      <Tabs
        label="Research Studio"
        tabs={[
          { to: "/research", label: "Research a question", end: true },
          { to: "/research/analyze", label: "Analyze documents" },
        ]}
      />
      <Outlet />
    </div>
  );
}

/** Projects that the person may add to. The result is kept there. */
export function ProjectField({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const projects = useProjects("", 1, 100).data?.results.filter((p) => p.level !== "view") ?? [];
  if (projects.length === 0) return null;
  return (
    <SelectField label="Project" hint="Uses its sources and keeps the result there" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">None</option>
      {projects.map((project) => (
        <option key={project.id} value={project.id}>
          {project.name}
        </option>
      ))}
    </SelectField>
  );
}

export function ModelField({ value, onChange }: { value: string | null; onChange: (id: string | null) => void }) {
  const { preferences } = useMe();
  const models = useAvailableModels().data ?? [];
  const usual = models.find((m) => m.id === preferences.default_model) ?? models.find((m) => m.is_default) ?? models[0];
  return (
    <SelectField label="Model" value={value ?? usual?.id ?? ""} onChange={(e) => onChange(e.target.value)}>
      {models.map((model) => (
        <option key={model.id} value={model.id}>
          {model.display_name}
        </option>
      ))}
    </SelectField>
  );
}

export function ResearchPage() {
  const [params] = useSearchParams();
  const [project, setProject] = useState(params.get("project") ?? "");
  return (
    <>
      {/* The sources belong to the project, so another project starts the choice again. */}
      <Form key={project} project={project} onProject={setProject} />
      <section aria-labelledby="earlier" className="mt-10">
        <h2 id="earlier" className="mb-2 font-semibold">
          Your research
        </h2>
        <RunList filter={{ kind: "research" }} empty="Your research will be listed here" />
      </section>
    </>
  );
}

const DEPTHS = [
  { value: "quick", label: "Quick: about 3 questions" },
  { value: "standard", label: "Standard: about 5 questions" },
  { value: "deep", label: "Deep: about 8 questions" },
];

function Form({ project, onProject }: { project: string; onProject: (id: string) => void }) {
  const [question, setQuestion] = useState(() => sessionStorage.getItem("research-question") ?? "");
  const [mode, setMode] = useState("internal");
  const [depth, setDepth] = useState("standard");
  const [review, setReview] = useState(true);
  const [model, setModel] = useState<string | null>(null);
  const [choosing, setChoosing] = useState(false);
  const sources = useSourceChoice(EVERYTHING, "ask", project || null);
  const start = useChangeRun<Run>();
  const navigate = useNavigate();
  const change = (text: string) => {
    sessionStorage.setItem("research-question", text);
    setQuestion(text);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { question, sources: sources.value ?? EVERYTHING, mode, depth, review_plan: review, model, project: project || null };
    start.mutate(
      { path: "research", body },
      {
        onSuccess: (run) => {
          sessionStorage.removeItem("research-question");
          navigate(`/runs/${run.id}`);
        },
      },
    );
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-muted">
        Agents split your question, search your documents for each part, compare what they find, and write a report in which every
        statement names its source.
      </p>
      {start.isError && <Notice tone="danger">{errorText(start.error)}</Notice>}
      <Field label="Question">
        {(props) => (
          <textarea
            {...props}
            required
            rows={3}
            maxLength={8000}
            className={`${inputClass} text-[15px]`}
            placeholder="What do you want to find out?"
            value={question}
            onChange={(e) => change(e.target.value)}
          />
        )}
      </Field>
      <div className="rounded-xl border p-2">
        <SourceBar choice={sources} />
        <Button variant="ghost" size="sm" onClick={() => setChoosing(true)}>
          <BookOpen className="size-4" aria-hidden />
          Choose sources
        </Button>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label="Material"
          hint="An administrator marks the libraries with imported material"
          value={mode}
          onChange={(e) => setMode(e.target.value)}
        >
          <option value="internal">Documents of the organization</option>
          <option value="imported">Imported from outside, and approved</option>
          <option value="both">Both</option>
        </SelectField>
        <SelectField label="Depth" hint="More questions take longer" value={depth} onChange={(e) => setDepth(e.target.value)}>
          {DEPTHS.map(({ value, label }) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <ModelField value={model} onChange={setModel} />
        <ProjectField value={project} onChange={onProject} />
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" className="accent-accent size-4" checked={review} onChange={(e) => setReview(e.target.checked)} />
        Show me the plan before the work begins
      </label>
      <div className="flex items-center gap-3">
        <Button type="submit" variant="primary" busy={start.isPending} disabled={!question.trim() || !sources.isReady}>
          {review ? "Make a plan" : "Start the research"}
        </Button>
        <span className="text-muted text-[13px]">
          It goes on when you leave this page. Something missing? Add it under{" "}
          <Link to="/knowledge" className="text-accent hover:underline">
            Knowledge
          </Link>
          .
        </span>
      </div>
      {choosing && <SourceDialog choice={sources} onClose={() => setChoosing(false)} />}
    </form>
  );
}
