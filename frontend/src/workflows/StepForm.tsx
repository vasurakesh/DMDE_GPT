import type { Edge } from "@xyflow/react";
import { ArrowRight, Plus, Trash2, X } from "lucide-react";
import { type ReactNode, useRef } from "react";

import { useAgents } from "@/agents/queries";
import { useSkills } from "@/skills/queries";
import { Button } from "@/ui/Button";
import { Field, inputClass, InputField, SelectField } from "@/ui/Field";
import { IconButton } from "@/ui/IconButton";

import { canConnect, type InputField as FormField, type NodeData, type Step, stepsBefore, TESTS, titleOf } from "./graph";

interface Props {
  step: Step;
  steps: Step[];
  edges: Edge[];
  onChange: (data: Partial<NodeData>) => void;
  onConnect: (target: string, branch: string) => void;
  onDisconnect: (id: string) => void;
  onRemove: () => void;
}

/** The settings of the chosen step. Its arrows can be changed here too, without a mouse. */
export function StepForm(props: Props) {
  const { step, steps, edges, onChange, onRemove } = props;
  const { data } = step;
  const agents = useAgents().data ?? [];
  const skills = useSkills().data?.filter((skill) => skill.is_usable) ?? [];
  const start = steps.find((node) => node.type === "input");
  const before = stepsBefore(step.id, edges);
  const places = [
    ...(start?.data.fields ?? []).map((field) => ({ name: field.name, label: field.label })),
    ...steps.filter((node) => before.includes(node.id) && node.type !== "input" && node.type !== "approval").map((node) => ({ name: node.id, label: titleOf(node) })),
  ];
  const text = { places, onChange };
  return (
    <div key={step.id} className="space-y-4">
      <InputField label="Name" maxLength={80} placeholder={titleOf(step)} value={data.title} onChange={(e) => onChange({ title: e.target.value })} />
      {step.type === "input" && <Fields fields={data.fields ?? []} onChange={(fields) => onChange({ fields })} />}
      {step.type === "agent" && (
        <>
          <TextField {...text} name="task" value={data.task ?? ""} label="Task" rows={7} hint="What the agent has to do." />
          <SelectField label="Agent" value={data.agent ?? ""} onChange={(e) => onChange({ agent: e.target.value || null })}>
            <option value="">One that fits</option>
            {agents.map((agent) => (
              <option key={agent.id} value={agent.id}>
                {agent.name}
              </option>
            ))}
          </SelectField>
          <SelectField label="Skill" value={data.skill ?? ""} onChange={(e) => onChange({ skill: e.target.value || null })}>
            <option value="">None</option>
            {skills.map((skill) => (
              <option key={skill.id} value={skill.id}>
                {skill.name}
              </option>
            ))}
          </SelectField>
        </>
      )}
      {step.type === "condition" && (
        <>
          <TextField {...text} name="text" value={data.text ?? ""} label="Look at this text" rows={3} />
          <SelectField label="Go on through “yes” if it" value={data.test} onChange={(e) => onChange({ test: e.target.value })}>
            {TESTS.map((test) => (
              <option key={test.value} value={test.value}>
                {test.label}
              </option>
            ))}
          </SelectField>
          {data.test !== "empty" && (
            <InputField
              label={data.test === "ask" ? "What it should be like" : "These words"}
              maxLength={500}
              value={data.value ?? ""}
              onChange={(e) => onChange({ value: e.target.value })}
            />
          )}
        </>
      )}
      {step.type === "approval" && (
        <>
          <InputField
            label="Question"
            hint="The run waits until you answer. A no ends it."
            maxLength={280}
            value={data.question ?? ""}
            onChange={(e) => onChange({ question: e.target.value })}
          />
          <TextField {...text} name="show" value={data.show ?? ""} label="Show this with it" rows={3} />
        </>
      )}
      {step.type === "output" && (
        <>
          <TextField {...text} name="text" value={data.text ?? ""} label="Text" rows={6} />
          <label className="flex items-center gap-2">
            <input type="checkbox" className="accent-accent size-4" checked={!!data.save} onChange={(e) => onChange({ save: e.target.checked })} />
            Save it as a document
          </label>
        </>
      )}
      {step.type === "condition" ? (
        <>
          <Arrows {...props} branch="yes" label="If yes, go to" />
          <Arrows {...props} branch="no" label="If no, go to" />
          <p className="text-muted text-xs">
            A step runs when at least one arrow that was taken leads to it. Steps on the other way are skipped.
          </p>
        </>
      ) : (
        step.type !== "output" && <Arrows {...props} branch="" label="Then go to" />
      )}
      {step.type !== "input" && (
        <Button size="sm" className="text-danger" onClick={onRemove}>
          <Trash2 className="size-4" aria-hidden />
          Remove this step
        </Button>
      )}
    </div>
  );
}

function Arrows({ step, steps, edges, branch, label, onConnect, onDisconnect }: Props & { branch: string; label: string }) {
  const own = edges.filter((edge) => edge.source === step.id && (edge.sourceHandle ?? "") === branch);
  const free = steps.filter((node) => canConnect(step.id, node.id, edges, steps) && !own.some((edge) => edge.target === node.id));
  const name = (id: string) => {
    const found = steps.find((node) => node.id === id);
    return found ? titleOf(found) : id;
  };
  return (
    <fieldset>
      <legend className="mb-1.5 font-medium">{label}</legend>
      <ul className="space-y-1">
        {own.map((edge) => (
          <li key={edge.id} className="bg-hover flex items-center gap-2 rounded-lg py-0.5 pr-1 pl-2.5">
            <ArrowRight className="text-muted size-3.5" aria-hidden />
            <span className="min-w-0 flex-1 truncate">{name(edge.target)}</span>
            <IconButton label={`Remove the arrow to ${name(edge.target)}`} onClick={() => onDisconnect(edge.id)}>
              <X className="size-4" />
            </IconButton>
          </li>
        ))}
      </ul>
      {free.length > 0 && (
        <select aria-label={`${label}: add a step`} className={`${inputClass} mt-1.5 h-9`} value="" onChange={(e) => onConnect(e.target.value, branch)}>
          <option value="">Add an arrow…</option>
          {free.map((node) => (
            <option key={node.id} value={node.id}>
              {titleOf(node)}
            </option>
          ))}
        </select>
      )}
    </fieldset>
  );
}

interface TextProps {
  name: "task" | "text" | "show";
  label: string;
  hint?: string;
  rows: number;
  value: string;
  places: { name: string; label: string }[];
  onChange: (data: Partial<NodeData>) => void;
}

/** A text that can contain what the person fills in, and the results of earlier steps. */
function TextField({ name, label, hint, rows, value, places, onChange }: TextProps): ReactNode {
  const area = useRef<HTMLTextAreaElement>(null);
  const insert = (place: string) => {
    const at = area.current?.selectionStart ?? value.length;
    onChange({ [name]: `${value.slice(0, at)}{{${place}}}${value.slice(at)}` });
    area.current?.focus();
  };
  return (
    <div>
      <Field label={label} hint={hint}>
        {(props) => (
          <textarea
            {...props}
            ref={area}
            rows={rows}
            maxLength={8000}
            className={inputClass}
            value={value}
            onChange={(e) => onChange({ [name]: e.target.value })}
          />
        )}
      </Field>
      {places.length > 0 && (
        <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs">
          <span className="text-muted">Insert:</span>
          {places.map((place) => (
            <button key={place.name} type="button" className="hover:bg-hover max-w-full truncate rounded border px-1.5 py-0.5" onClick={() => insert(place.name)}>
              {place.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** What the person fills in when a run starts. */
function Fields({ fields, onChange }: { fields: FormField[]; onChange: (fields: FormField[]) => void }) {
  const change = (index: number, value: Partial<FormField>) => onChange(fields.map((field, i) => (i === index ? { ...field, ...value } : field)));
  const add = () => {
    let number = fields.length + 1;
    while (fields.some((field) => field.name === `field_${number}`)) number += 1;
    onChange([...fields, { name: `field_${number}`, label: "", long: false }]);
  };
  return (
    <fieldset className="space-y-2">
      <legend className="font-medium">What to fill in at the start</legend>
      {fields.map((field, index) => (
        <div key={field.name} className="rounded-lg border p-2">
          <div className="flex items-center gap-1">
            <input
              aria-label={`Name of field ${index + 1}`}
              placeholder="Such as: Topic"
              className={inputClass}
              maxLength={80}
              value={field.label}
              onChange={(e) => change(index, { label: e.target.value })}
            />
            <IconButton label={`Remove field ${index + 1}`} onClick={() => onChange(fields.filter((_, i) => i !== index))}>
              <X className="size-4" />
            </IconButton>
          </div>
          <label className="mt-1.5 flex items-center gap-2 text-[13px]">
            <input type="checkbox" className="accent-accent" checked={field.long} onChange={(e) => change(index, { long: e.target.checked })} />
            For a long text
          </label>
        </div>
      ))}
      <Button size="sm" disabled={fields.length >= 20} onClick={add}>
        <Plus className="size-4" aria-hidden />
        Add a field
      </Button>
    </fieldset>
  );
}
