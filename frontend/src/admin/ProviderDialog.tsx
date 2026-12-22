import { type FormEvent, useState } from "react";

import { errorText, fieldError, type Schema } from "@/api/client";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { InputField, SelectField } from "@/ui/Field";
import { Notice } from "@/ui/State";

import { type Provider, useChangeRegistry } from "./models";

const DEFAULT_URL = { ollama: "http://ollama:11434", vllm: "http://vllm:8000", llamacpp: "http://inference:8080" };

export function ProviderDialog({ provider, onClose }: { provider: Provider | null; onClose: () => void }) {
  const [form, setForm] = useState({
    name: provider?.name ?? "",
    kind: provider?.kind ?? ("ollama" as Schema["ProviderKindEnum"]),
    base_url: provider?.base_url ?? DEFAULT_URL.ollama,
    is_enabled: provider?.is_enabled ?? true,
  });
  const save = useChangeRegistry();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      { path: provider ? `providers/${provider.id}` : "providers", method: provider ? "PATCH" : "POST", body: form },
      { onSuccess: onClose },
    );
  };
  return (
    <Dialog title={provider ? `Edit ${provider.name}` : "Add model server"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <InputField
          label="Name"
          required
          value={form.name}
          error={fieldError(save.error, "name")}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <SelectField
          label="Software"
          value={form.kind}
          onChange={(e) => {
            const kind = e.target.value as keyof typeof DEFAULT_URL;
            setForm({ ...form, kind, base_url: DEFAULT_URL[kind] });
          }}
        >
          <option value="ollama">Ollama</option>
          <option value="vllm">vLLM</option>
          <option value="llamacpp">llama.cpp</option>
        </SelectField>
        <InputField
          label="Address"
          required
          hint="A name on the internal network. For a server on another machine, see the installation manual."
          value={form.base_url}
          error={fieldError(save.error, "base_url")}
          onChange={(e) => setForm({ ...form, base_url: e.target.value })}
        />
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="accent-accent size-4"
            checked={form.is_enabled}
            onChange={(e) => setForm({ ...form, is_enabled: e.target.checked })}
          />
          Use this server
        </label>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
