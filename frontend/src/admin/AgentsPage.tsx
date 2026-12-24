import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { type FormEvent, useState } from "react";

import { api, errorText, fieldError, type Schema } from "@/api/client";
import { useTools } from "@/skills/queries";
import { Badge } from "@/ui/Badge";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { Field, inputClass, InputField } from "@/ui/Field";
import { Notice, QueryState } from "@/ui/State";
import { Table } from "@/ui/Table";

type Agent = Schema["AdminAgent"];

export function AgentsPage() {
  const [editing, setEditing] = useState<Agent | "new" | null>(null);
  const query = useQuery({ queryKey: ["admin-agents"], queryFn: () => api<Agent[]>("admin/agents") });
  return (
    <div className="space-y-10">
      <section aria-labelledby="agents">
        <div className="mb-3 flex items-start justify-between gap-4">
          <div>
            <h2 id="agents" className="font-semibold">
              Agents
            </h2>
            <p className="text-muted">An agent is a set of instructions and the tools that it may use, always with the rights of the person who asks.</p>
          </div>
          <Button onClick={() => setEditing("new")}>
            <Plus className="size-4" aria-hidden />
            New agent
          </Button>
        </div>
        <QueryState query={query}>
          {(agents) => (
            <Table label="Agents" headings={["Agent", "Tools", "Most steps", "State", "Actions"]}>
              {agents.map((agent) => (
                <tr key={agent.id}>
                  <td>
                    <span className="font-medium">{agent.name}</span>
                    <span className="text-muted block text-[13px]">{agent.description}</span>
                    {agent.is_changed && <span className="text-muted block text-[13px]">Changed here, so updates leave it alone</span>}
                  </td>
                  <td className="tabular-nums">{agent.tools?.length ?? 0}</td>
                  <td className="tabular-nums">{agent.max_steps}</td>
                  <td>
                    <Badge tone={agent.is_enabled ? "good" : "off"}>{agent.is_enabled ? "On" : "Off"}</Badge>
                  </td>
                  <td>
                    <Button size="sm" onClick={() => setEditing(agent)}>
                      Change
                    </Button>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </QueryState>
      </section>
      <SandboxState />
      {editing && <AgentDialog agent={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function SandboxState() {
  const query = useQuery({ queryKey: ["admin-sandbox"], queryFn: () => api<Schema["Sandbox"]>("admin/sandbox"), refetchInterval: 30_000 });
  return (
    <section aria-labelledby="sandbox">
      <h2 id="sandbox" className="mb-2 font-semibold">
        Sandbox for scripts
      </h2>
      <QueryState query={query}>
        {(sandbox) => (
          <div className="space-y-1 rounded-xl border p-4">
            <Badge tone={sandbox.healthy ? "good" : sandbox.is_set_up ? "bad" : "off"}>
              {sandbox.healthy ? "Working" : sandbox.is_set_up ? "Not working" : "Not set up"}
            </Badge>
            <p className="text-muted">
              {sandbox.healthy
                ? `Scripts of approved skills run on their own machine, each in a new container (${sandbox.detail}) without a network.`
                : sandbox.detail}
              {!sandbox.is_set_up && " Everything else works. The installation manual says how to add a machine for them."}
            </p>
          </div>
        )}
      </QueryState>
    </section>
  );
}

function AgentDialog({ agent, onClose }: { agent: Agent | null; onClose: () => void }) {
  const [form, setForm] = useState({
    code: agent?.code ?? "",
    name: agent?.name ?? "",
    description: agent?.description ?? "",
    instructions: agent?.instructions ?? "",
    tools: agent?.tools ?? [],
    max_steps: agent?.max_steps ?? 12,
    is_enabled: agent?.is_enabled ?? true,
  });
  const tools = useTools();
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: ({ method, body }: { method: string; body?: unknown }) => api(`admin/agents${agent ? `/${agent.id}` : ""}`, method, body),
    onSuccess: () => {
      onClose();
      client.invalidateQueries({ queryKey: ["agents"] });
      return client.invalidateQueries({ queryKey: ["admin-agents"] });
    },
  });
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate({ method: agent ? "PATCH" : "POST", body: form });
  };
  const error = (name: string) => fieldError(save.error, name);
  return (
    <Dialog title={agent ? agent.name : "New agent"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        {!agent && (
          <InputField
            label="Short name"
            hint="Lower case letters, digits and hyphens. It cannot change later."
            required
            maxLength={40}
            pattern="[a-z0-9_\-]+"
            value={form.code}
            error={error("code")}
            onChange={(e) => set({ code: e.target.value })}
          />
        )}
        <InputField label="Name" required value={form.name} error={error("name")} onChange={(e) => set({ name: e.target.value })} />
        <InputField
          label="Description"
          hint="The model chooses the agent by this text."
          required
          value={form.description}
          error={error("description")}
          onChange={(e) => set({ description: e.target.value })}
        />
        <Field label="Instructions" error={error("instructions")}>
          {(props) => (
            <textarea
              {...props}
              rows={7}
              maxLength={20_000}
              className={inputClass}
              value={form.instructions}
              onChange={(e) => set({ instructions: e.target.value })}
            />
          )}
        </Field>
        <fieldset>
          <legend className="mb-1.5 font-medium">Tools</legend>
          <QueryState query={tools}>
            {(data) => (
              <div className="grid gap-1.5 sm:grid-cols-2">
                {data.map((tool) => (
                  <label key={tool.name} className="flex items-start gap-2 text-[13px]">
                    <input
                      type="checkbox"
                      className="accent-accent mt-0.5"
                      checked={form.tools.includes(tool.name)}
                      onChange={(e) => set({ tools: e.target.checked ? [...form.tools, tool.name] : form.tools.filter((t) => t !== tool.name) })}
                    />
                    {tool.title}
                  </label>
                ))}
              </div>
            )}
          </QueryState>
        </fieldset>
        <InputField
          label="Most steps for one request"
          type="number"
          required
          min={1}
          max={50}
          value={form.max_steps}
          error={error("max_steps")}
          onChange={(e) => set({ max_steps: e.target.valueAsNumber })}
        />
        <label className="flex items-center gap-2">
          <input type="checkbox" className="accent-accent size-4" checked={form.is_enabled} onChange={(e) => set({ is_enabled: e.target.checked })} />
          People can use it
        </label>
        <div className="flex items-center gap-2">
          {agent && !agent.is_builtin && (
            <Button className="text-danger mr-auto" disabled={save.isPending} onClick={() => save.mutate({ method: "DELETE" })}>
              Delete
            </Button>
          )}
          <Button className={agent && !agent.is_builtin ? "" : "ml-auto"} onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
