import { type FormEvent, useState } from "react";

import { errorText, fieldError } from "@/api/client";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { Field, inputClass, InputField, SelectField } from "@/ui/Field";
import { Notice } from "@/ui/State";

import { type Model, type Provider, useChangeRegistry } from "./models";

/** What each engine setting looks like for the kinds of model in use today. */
const REASONING_PRESETS: Record<string, { label: string; map: Record<string, unknown> }> = {
  none: { label: "No reasoning", map: {} },
  switch: { label: "On or off", map: { fast: false, balanced: true, deep: true, maximum: true } },
  effort: {
    label: "Levels: low, medium, high",
    map: { fast: "low", balanced: "medium", deep: "high", maximum: "high" },
  },
};

type Draft = Partial<Model> & { provider: string; engine_name: string };

interface Props {
  draft: Draft;
  providers: Provider[];
  onClose: () => void;
}

export function ModelDialog({ draft, providers, onClose }: Props) {
  const [form, setForm] = useState({
    provider: draft.provider,
    engine_name: draft.engine_name,
    display_name: draft.display_name ?? draft.engine_name.replace(/:latest$/, ""),
    description: draft.description ?? "",
    context_tokens: draft.context_tokens ?? 8192,
    max_output_tokens: draft.max_output_tokens ?? 2048,
    max_parallel: draft.max_parallel ?? 2,
    temperature: draft.temperature ?? 0.7,
  });
  const [reasoning, setReasoning] = useState(JSON.stringify(draft.reasoning ?? {}));
  const [badJson, setBadJson] = useState(false);
  const save = useChangeRegistry();
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    let map: unknown;
    try {
      map = JSON.parse(reasoning || "{}");
    } catch {
      setBadJson(true);
      return;
    }
    setBadJson(false);
    const body = { ...form, reasoning: map };
    save.mutate(
      draft.id
        ? { path: `models/${draft.id}`, method: "PATCH", body }
        : { path: "models", method: "POST", body: { ...body, role: "chat", is_active: true } },
      { onSuccess: onClose },
    );
  };
  const error = (name: string) => fieldError(save.error, name);
  const number = (name: "context_tokens" | "max_output_tokens" | "max_parallel" | "temperature") => ({
    type: "number",
    required: true,
    value: form[name],
    error: error(name),
    onChange: (e: { target: HTMLInputElement }) => set({ [name]: e.target.valueAsNumber }),
  });
  const preset =
    Object.entries(REASONING_PRESETS).find(([, p]) => JSON.stringify(p.map) === reasoning)?.[0] ?? "custom";
  return (
    <Dialog title={draft.id ? `Edit ${draft.display_name}` : "Register model"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <InputField
            label="Name shown to people"
            required
            value={form.display_name}
            error={error("display_name")}
            onChange={(e) => set({ display_name: e.target.value })}
          />
          <InputField
            label="Name on the model server"
            required
            value={form.engine_name}
            error={error("engine_name")}
            onChange={(e) => set({ engine_name: e.target.value })}
          />
        </div>
        <InputField
          label="Description (optional)"
          maxLength={300}
          value={form.description}
          onChange={(e) => set({ description: e.target.value })}
        />
        <SelectField label="Model server" value={form.provider} onChange={(e) => set({ provider: e.target.value })}>
          {providers.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </SelectField>
        <div className="grid gap-4 sm:grid-cols-2">
          <InputField label="Context size (tokens)" hint="Larger values need more memory." min={1024} {...number("context_tokens")} />
          <InputField label="Longest answer (tokens)" min={64} {...number("max_output_tokens")} />
          <InputField label="Answers at the same time" hint="Others wait in line." min={1} {...number("max_parallel")} />
          <InputField label="Temperature" min={0} max={2} step={0.05} {...number("temperature")} />
        </div>
        <SelectField
          label="Reasoning"
          value={preset}
          onChange={(e) => {
            const chosen = REASONING_PRESETS[e.target.value];
            setReasoning(chosen ? JSON.stringify(chosen.map) : '{"fast": "low"}');
          }}
        >
          {Object.entries(REASONING_PRESETS).map(([key, { label }]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
          <option value="custom">Custom</option>
        </SelectField>
        {preset === "custom" && (
          <Field
            label="Engine setting for each level"
            hint='JSON with the keys fast, balanced, deep and maximum, such as {"fast": "low", "deep": "xhigh"}.'
            error={badJson ? "This is not valid JSON." : error("reasoning")}
          >
            {(props) => (
              <textarea
                {...props}
                rows={3}
                className={`${inputClass} font-mono text-[13px]`}
                value={reasoning}
                onChange={(e) => setReasoning(e.target.value)}
              />
            )}
          </Field>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            {draft.id ? "Save" : "Register and turn on"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
