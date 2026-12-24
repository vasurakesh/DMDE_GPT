import { type FormEvent, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { errorText, fieldError } from "@/api/client";
import { Button } from "@/ui/Button";
import { Field, inputClass, InputField, SelectField } from "@/ui/Field";
import { Notice, QueryState } from "@/ui/State";

import { CATEGORIES, type Category, type Skill, useChangeSkill, useSkill, useTools } from "./queries";

const START = `# What to do

1. Read the document that the user names.
2. …

# How the result looks

…
`;

export function NewSkillPage() {
  return <Editor />;
}

export function EditSkillPage() {
  const { id = "" } = useParams();
  return <QueryState query={useSkill(id)}>{(skill) => <Editor key={id} skill={skill} />}</QueryState>;
}

function Editor({ skill }: { skill?: Skill }) {
  const version = skill?.version;
  const [form, setForm] = useState({
    name: skill?.name ?? "",
    category: skill?.category ?? ("other" as Category),
    description: version?.description ?? "",
    inputs: version?.metadata.inputs ?? "",
    output: version?.metadata.output ?? "",
    instructions: version?.instructions ?? START,
    tools: version?.tools ?? [],
  });
  const tools = useTools();
  const save = useChangeSkill();
  const navigate = useNavigate();
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const target = skill ? { path: `skills/${skill.id}`, method: "PUT" } : { path: "skills", method: "POST" };
    save.mutate({ ...target, body: form }, { onSuccess: (made) => navigate(`/skills/${made.id}`) });
  };
  const error = (name: string) => fieldError(save.error, name);
  return (
    <form onSubmit={submit} className="max-w-3xl space-y-5">
      <h2 className="text-lg font-semibold">{skill ? `Change ${skill.name}` : "New skill"}</h2>
      {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">
        <InputField
          label="Name"
          hint={skill ? "The name of a skill cannot change." : "Lower case letters, digits and hyphens. People type it after the /"}
          required
          disabled={!!skill}
          maxLength={64}
          pattern="[a-z0-9]+(-[a-z0-9]+)*"
          value={form.name}
          error={error("name")}
          onChange={(e) => set({ name: e.target.value })}
        />
        <SelectField label="Category" value={form.category} onChange={(e) => set({ category: e.target.value as Category })}>
          {Object.entries(CATEGORIES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
      </div>
      <InputField
        label="Description"
        hint="What it does and when to use it. The agent chooses by this text."
        required
        maxLength={1024}
        value={form.description}
        error={error("description")}
        onChange={(e) => set({ description: e.target.value })}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <InputField label="What to give it" maxLength={300} value={form.inputs} onChange={(e) => set({ inputs: e.target.value })} />
        <InputField label="What comes out" maxLength={300} value={form.output} onChange={(e) => set({ output: e.target.value })} />
      </div>
      <Field label="Instructions for the model" hint="Markdown. Name the steps, and say how the result should look." error={error("instructions")}>
        {(props) => (
          <textarea
            {...props}
            required
            rows={18}
            maxLength={60_000}
            className={`${inputClass} font-mono text-[13px]`}
            value={form.instructions}
            onChange={(e) => set({ instructions: e.target.value })}
          />
        )}
      </Field>
      <fieldset>
        <legend className="font-medium">Tools that it may use</legend>
        <p className="text-muted mb-2 text-[13px]">Choose only what it needs. Everything else is refused.</p>
        <QueryState query={tools}>
          {(data) => (
            <div className="grid gap-x-4 gap-y-1.5 sm:grid-cols-2">
              {data.map((tool) => (
                <label key={tool.name} className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    className="accent-accent mt-0.5 size-4"
                    checked={form.tools.includes(tool.name)}
                    onChange={(e) =>
                      set({ tools: e.target.checked ? [...form.tools, tool.name] : form.tools.filter((t) => t !== tool.name) })
                    }
                  />
                  <span>
                    {tool.title}
                    {tool.effect === "change" && <span className="text-muted"> (asks first)</span>}
                  </span>
                </label>
              ))}
            </div>
          )}
        </QueryState>
      </fieldset>
      {skill && skill.version.files.length > 0 && (
        <p className="text-muted">Its {skill.version.files.length} files stay as they are. To change them, install a new ZIP file.</p>
      )}
      <div className="flex gap-2">
        <Button type="submit" variant="primary" busy={save.isPending}>
          {skill ? "Save as a new version" : "Create"}
        </Button>
        <Button onClick={() => navigate(-1)}>Cancel</Button>
      </div>
    </form>
  );
}
