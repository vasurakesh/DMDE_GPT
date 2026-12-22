import { type FormEvent, type ReactNode, useState } from "react";
import { useNavigate, useOutletContext } from "react-router";

import { errorText, fieldError } from "@/api/client";
import { useCan, useMe } from "@/auth/session";
import { REASONING_CHOICES } from "@/chat/Composer";
import { useAvailableModels } from "@/chat/queries";
import { Grants, type LevelChoice } from "@/knowledge/AccessDialog";
import type { Grant } from "@/knowledge/queries";
import { Button } from "@/ui/Button";
import { Confirm, Dialog } from "@/ui/Dialog";
import { Field, inputClass, InputField, SelectField } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Section } from "@/ui/Section";
import { Notice, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { type Instruction, type ProjectDetail, useChangeProject, useInstructions, useMembers } from "./queries";

const LEVELS: LevelChoice[] = [
  { value: "view", label: "Can read and chat" },
  { value: "edit", label: "Can add files, notes and memory" },
  { value: "manage", label: "Can also change settings and members" },
];

export function ProjectSettings() {
  const project = useOutletContext<ProjectDetail>();
  const canManage = useCan()("projects.use") && project.level === "manage";
  return (
    <div className="*:first:border-t-0 *:first:pt-0">
      {!canManage && <p className="text-muted pb-4">Only managers of the project can change its settings.</p>}
      <Section title="Instructions" text="Every answer in the project follows them.">
        <Instructions project={project} canManage={canManage} />
      </Section>
      {canManage && (
        <Section title="Project and answers" text="What new chats in the project start with.">
          <GeneralForm project={project} />
        </Section>
      )}
      <Section title="Members" text="Nobody else can find or open the project.">
        <Members project={project} canManage={canManage} />
      </Section>
      <Section title="Leave or delete" text="Your chats in the project close with it.">
        <Ending project={project} canManage={canManage} />
      </Section>
    </div>
  );
}

function Instructions({ project, canManage }: { project: ProjectDetail; canManage: boolean }) {
  const [text, setText] = useState(project.instructions);
  const [showHistory, setShowHistory] = useState(false);
  const save = useChangeProject<Instruction>();
  const toast = useToast();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      { path: `${project.id}/instructions`, method: "POST", body: { text } },
      { onSuccess: (made) => toast(`Saved as version ${made.number}.`) },
    );
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
      <Field
        label="Instructions for the AI"
        hint="For example what the project is about, the words to use, or the form that answers should have."
      >
        {(props) => (
          <textarea
            {...props}
            rows={8}
            maxLength={8000}
            readOnly={!canManage}
            className={inputClass}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        )}
      </Field>
      <div className="flex gap-2">
        {canManage && (
          <Button type="submit" variant="primary" busy={save.isPending} disabled={text === project.instructions}>
            Save instructions
          </Button>
        )}
        <Button onClick={() => setShowHistory(true)}>Earlier versions</Button>
      </div>
      {showHistory && (
        <History
          project={project.id}
          onClose={() => setShowHistory(false)}
          onUse={
            canManage
              ? (old) => {
                  setText(old);
                  setShowHistory(false);
                }
              : undefined
          }
        />
      )}
    </form>
  );
}

interface HistoryProps {
  project: string;
  onUse?: (text: string) => void;
  onClose: () => void;
}

function History({ project, onUse, onClose }: HistoryProps) {
  const [page, setPage] = useState(1);
  return (
    <Dialog title="Versions of the instructions" onClose={onClose}>
      <QueryState query={useInstructions(project, page)}>
        {(data) => (
          <>
            {data.results.length === 0 && <p className="text-muted">There are no instructions yet.</p>}
            <ol className="space-y-4">
              {data.results.map((version) => (
                <li key={version.number} className="rounded-lg border p-3">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <p>
                      <span className="font-medium">Version {version.number}</span>
                      <span className="text-muted ml-2 text-[13px]">
                        {version.created_by_name}, {formatDateTime(version.created_at)}
                      </span>
                    </p>
                    {onUse && (
                      <Button size="sm" onClick={() => onUse(version.text)}>
                        Put in the box
                      </Button>
                    )}
                  </div>
                  <p className="max-h-48 overflow-y-auto whitespace-pre-wrap">{version.text || "Empty"}</p>
                </li>
              ))}
            </ol>
            <Pager page={page} data={data} onChange={setPage} />
          </>
        )}
      </QueryState>
    </Dialog>
  );
}

function GeneralForm({ project }: { project: ProjectDetail }) {
  const { name, description, default_model, reasoning_level, answer_from_sources, use_memory } = project;
  const [form, setForm] = useState({
    name,
    description,
    default_model,
    reasoning_level,
    answer_from_sources,
    use_memory,
  });
  const models = useAvailableModels();
  const save = useChangeProject();
  const toast = useToast();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate({ path: project.id, method: "PATCH", body: form }, { onSuccess: () => toast("Saved.") });
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
      <InputField
        label="Name"
        required
        maxLength={120}
        value={form.name}
        error={fieldError(save.error, "name")}
        onChange={(e) => setForm({ ...form, name: e.target.value })}
      />
      <InputField
        label="Description"
        maxLength={500}
        value={form.description}
        onChange={(e) => setForm({ ...form, description: e.target.value })}
      />
      <SelectField
        label="Model"
        value={form.default_model ?? ""}
        onChange={(e) => setForm({ ...form, default_model: e.target.value || null })}
      >
        <option value="">Each member's own choice</option>
        {models.data?.map((model) => (
          <option key={model.id} value={model.id}>
            {model.display_name}
          </option>
        ))}
      </SelectField>
      <SelectField
        label="Reasoning"
        value={form.reasoning_level}
        onChange={(e) => setForm({ ...form, reasoning_level: e.target.value as typeof form.reasoning_level })}
      >
        <option value="">Each member's own choice</option>
        {REASONING_CHOICES.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.label}: {choice.description.toLowerCase()}
          </option>
        ))}
      </SelectField>
      <Check checked={!!form.answer_from_sources} onChange={(on) => setForm({ ...form, answer_from_sources: on })}>
        New chats answer from the sources of the project
      </Check>
      <Check checked={!!form.use_memory} onChange={(on) => setForm({ ...form, use_memory: on })}>
        Answers use the memory of the project
      </Check>
      <Button type="submit" variant="primary" busy={save.isPending}>
        Save
      </Button>
    </form>
  );
}

function Check(props: { checked: boolean; onChange: (on: boolean) => void; children: ReactNode }) {
  return (
    <label className="flex items-center gap-2">
      <input
        type="checkbox"
        className="accent-accent size-4"
        checked={props.checked}
        onChange={(e) => props.onChange(e.target.checked)}
      />
      {props.children}
    </label>
  );
}

function Members({ project, canManage }: { project: ProjectDetail; canManage: boolean }) {
  const query = useMembers(project.id);
  const [draft, setDraft] = useState<Grant[] | null>(null);
  const save = useChangeProject();
  const toast = useToast();
  return (
    <QueryState query={query}>
      {(data) => (
        <div className="space-y-4">
          {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
          <p className="text-muted">{data.owner_name} owns the project.</p>
          {canManage ? (
            <>
              <Grants grants={draft ?? data.grants} levels={LEVELS} onChange={setDraft} />
              <Button
                variant="primary"
                disabled={!draft}
                busy={save.isPending}
                onClick={() =>
                  save.mutate(
                    { path: `${project.id}/members`, method: "PUT", body: { grants: draft } },
                    {
                      onSuccess: () => {
                        setDraft(null);
                        toast("The members were saved.");
                      },
                    },
                  )
                }
              >
                Save members
              </Button>
            </>
          ) : (
            <ul aria-label="Members" className="divide-y rounded-xl border">
              {data.grants.map((grant) => (
                <li key={grant.user ?? grant.group ?? "everyone"} className="flex justify-between gap-3 px-3 py-2.5">
                  <span className="font-medium">{grant.name}</span>
                  <span className="text-muted">{LEVELS.find((l) => l.value === grant.level)?.label}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </QueryState>
  );
}

function Ending({ project, canManage }: { project: ProjectDetail; canManage: boolean }) {
  const me = useMe();
  const [dialog, setDialog] = useState<"leave" | "delete" | null>(null);
  const change = useChangeProject();
  const navigate = useNavigate();
  const toast = useToast();
  const isOwner = project.owner === me.id;
  const run = (path: string, method: "POST" | "DELETE", done: string) =>
    change.mutate(
      { path, method },
      {
        onSuccess: () => {
          toast(done);
          navigate("/projects");
        },
        onError: (error) => {
          toast(errorText(error), true);
          setDialog(null);
        },
      },
    );
  return (
    <div className="flex flex-wrap gap-2">
      {!isOwner && <Button onClick={() => setDialog("leave")}>Leave the project</Button>}
      {canManage && (
        <Button className="text-danger" onClick={() => setDialog("delete")}>
          Delete the project
        </Button>
      )}
      {dialog === "leave" && (
        <Confirm
          title={`Leave ${project.name}?`}
          text="You can no longer open the project or your chats in it. They come back if someone adds you again."
          action="Leave"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() => run(`${project.id}/leave`, "POST", "You left the project.")}
        />
      )}
      {dialog === "delete" && (
        <Confirm
          title={`Delete ${project.name}?`}
          text="Its notebooks, notes and memory disappear for everyone, and so do the chats that members had in it. Connected libraries stay."
          action="Delete"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() => run(project.id, "DELETE", "The project was deleted.")}
        />
      )}
    </div>
  );
}
