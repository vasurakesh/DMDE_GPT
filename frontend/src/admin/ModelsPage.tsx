import { Plus } from "lucide-react";
import { type ComponentProps, useState } from "react";

import { errorText } from "@/api/client";
import { Badge } from "@/ui/Badge";
import { Button } from "@/ui/Button";
import { Confirm } from "@/ui/Dialog";
import { Empty, LoadError, Loading, Notice } from "@/ui/State";
import { Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { ModelDialog } from "./ModelDialog";
import { type Model, type Provider, useChangeRegistry, useModels, useProviders, useRegistryStatus } from "./models";
import { ProviderDialog } from "./ProviderDialog";

const SOFTWARE = { ollama: "Ollama", vllm: "vLLM", llamacpp: "llama.cpp" };
const ROLES = { chat: "Chat", embedding: "Document search", reranking: "Reranking" };

export function ModelsPage() {
  const models = useModels();
  const providers = useProviders();
  const status = useRegistryStatus();
  const change = useChangeRegistry();
  const toast = useToast();
  const [draft, setDraft] = useState<ComponentProps<typeof ModelDialog>["draft"] | null>(null);
  const [server, setServer] = useState<Provider | "new" | null>(null);
  const [removing, setRemoving] = useState<{ path: string; name: string } | null>(null);

  const error = models.error ?? providers.error;
  if (error) return <LoadError error={error} onRetry={() => Promise.all([models.refetch(), providers.refetch()])} />;
  if (!models.data || !providers.data) return <Loading />;

  const run = (input: Parameters<typeof change.mutate>[0]) =>
    change.mutate(input, { onError: (e) => toast(errorText(e), true) });
  const health = (model: Model) => status.data?.models.find((m) => m.id === model.id);
  const serverHealth = (p: Provider) => status.data?.providers.find((s) => s.id === p.id);
  return (
    <div className="space-y-8">
      {status.data && !status.data.gateway_ok && (
        <Notice tone="warning">
          The model gateway is not reporting. The states below may be out of date, and answers may fail.
        </Notice>
      )}
      <section aria-labelledby="models">
        <h2 id="models" className="mb-2 font-semibold">
          Models
        </h2>
        {models.data.length === 0 ? (
          <div className="rounded-xl border">
            <Empty title="No model is registered">Register one of the installed models below.</Empty>
          </div>
        ) : (
          <Table label="Models" headings={["Model", "Used for", "Server", "State", "In use", "Actions"]}>
            {models.data.map((model) => (
              <tr key={model.id}>
                <td>
                  <p className="font-medium">
                    {model.display_name}
                    {model.is_default && (
                      <span className="bg-accent-soft ml-2 rounded px-1.5 py-0.5 text-xs">Default</span>
                    )}
                  </p>
                  <p className="text-muted">{model.engine_name}</p>
                </td>
                <td>{ROLES[model.role]}</td>
                <td>{model.provider_name}</td>
                <td>
                  {!model.is_active ? (
                    <Badge tone="off">Turned off</Badge>
                  ) : health(model)?.available ? (
                    <Badge tone="good">Ready</Badge>
                  ) : (
                    <Badge tone="bad">Not available</Badge>
                  )}
                </td>
                <td className="whitespace-nowrap tabular-nums">
                  {health(model)?.running ?? 0} of {model.max_parallel}, {health(model)?.queued ?? 0} waiting
                </td>
                <td>
                  <div className="flex gap-1.5">
                    <Button size="sm" onClick={() => setDraft(model)}>
                      Edit
                    </Button>
                    {!model.is_default && model.is_active && (
                      <Button size="sm" onClick={() => run({ path: `models/${model.id}/default`, method: "POST" })}>
                        Make default
                      </Button>
                    )}
                    {!model.is_default && (
                      <Button
                        size="sm"
                        onClick={() =>
                          run({ path: `models/${model.id}`, method: "PATCH", body: { is_active: !model.is_active } })
                        }
                      >
                        {model.is_active ? "Turn off" : "Turn on"}
                      </Button>
                    )}
                    {!model.is_active && (
                      <Button
                        size="sm"
                        onClick={() => setRemoving({ path: `models/${model.id}`, name: model.display_name })}
                      >
                        Remove
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </section>
      {!!status.data?.unregistered.length && (
        <section aria-labelledby="installed">
          <h2 id="installed" className="mb-2 font-semibold">
            Installed but not registered
          </h2>
          <Table label="Installed but not registered" headings={["Name on the server", "Server", "Actions"]}>
            {status.data.unregistered.map((found) => (
              <tr key={found.provider + found.engine_name}>
                <td>{found.engine_name}</td>
                <td>{found.provider_name}</td>
                <td>
                  <Button
                    size="sm"
                    onClick={() => setDraft({ provider: found.provider, engine_name: found.engine_name })}
                  >
                    Register
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        </section>
      )}
      <section aria-labelledby="servers">
        <div className="mb-2 flex items-center justify-between">
          <h2 id="servers" className="font-semibold">
            Model servers
          </h2>
          <Button size="sm" onClick={() => setServer("new")}>
            <Plus className="size-4" aria-hidden />
            Add server
          </Button>
        </div>
        {providers.data.length === 0 ? (
          <div className="rounded-xl border">
            <Empty title="No model server yet">Add the server that runs your models.</Empty>
          </div>
        ) : (
          <Table label="Model servers" headings={["Name", "Software", "Address", "State", "Actions"]}>
            {providers.data.map((provider) => (
              <tr key={provider.id}>
                <td className="font-medium">{provider.name}</td>
                <td>{SOFTWARE[provider.kind]}</td>
                <td className="font-mono text-[13px]">{provider.base_url}</td>
                <td>
                  {!provider.is_enabled ? (
                    <Badge tone="off">Turned off</Badge>
                  ) : serverHealth(provider)?.healthy ? (
                    <Badge tone="good">Working</Badge>
                  ) : (
                    <Badge tone="bad">{serverHealth(provider)?.error || "No reading yet"}</Badge>
                  )}
                </td>
                <td>
                  <div className="flex gap-1.5">
                    <Button size="sm" onClick={() => setServer(provider)}>
                      Edit
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => setRemoving({ path: `providers/${provider.id}`, name: provider.name })}
                    >
                      Remove
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </section>
      {draft && <ModelDialog draft={draft} providers={providers.data} onClose={() => setDraft(null)} />}
      {server && <ProviderDialog provider={server === "new" ? null : server} onClose={() => setServer(null)} />}
      {removing && (
        <Confirm
          title={`Remove ${removing.name}?`}
          text="It is only taken off this list. Model files on the server stay where they are."
          action="Remove"
          busy={change.isPending}
          onClose={() => setRemoving(null)}
          onConfirm={() => {
            run({ path: removing.path, method: "DELETE" });
            setRemoving(null);
          }}
        />
      )}
    </div>
  );
}
