import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, errorText, fieldError, type Schema } from "@/api/client";
import { Button } from "@/ui/Button";
import { InputField } from "@/ui/Field";
import { formatBytes, formatDateTime } from "@/ui/format";
import { Stat } from "@/ui/Stat";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

import { Owners } from "./Owners";

type KnowledgeStatus = Schema["KnowledgeStatus"];
type Settings = Schema["RetrievalSettings"];

export function KnowledgePage() {
  const query = useQuery({
    queryKey: ["admin-knowledge"],
    queryFn: () => api<KnowledgeStatus>("admin/knowledge"),
    refetchInterval: 5_000,
  });
  return (
    <div className="space-y-8">
      <QueryState query={query}>{(data) => <Status data={data} />}</QueryState>
      <Owners path="libraries" title="Libraries and their owners" />
    </div>
  );
}

function duration(seconds: number | null): string {
  if (seconds === null) return "None yet";
  return seconds < 90 ? `${seconds} s` : `${Math.round(seconds / 60)} min`;
}

function Status({ data }: { data: KnowledgeStatus }) {
  const count = (value: number) => value.toLocaleString();
  return (
    <>
      {!data.embedding_model && (
        <Notice tone="warning">
          Documents cannot be searched yet. Register a model for document search under Models, and make it the default.
        </Notice>
      )}
      {data.to_reindex > 0 && data.search_model && data.search_model !== data.embedding_model && (
        <Notice tone="warning">
          {count(data.to_reindex)} documents are still to be indexed with {data.embedding_model}. Until then searches use{" "}
          {data.search_model}.
        </Notice>
      )}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Documents" value={count(data.documents)} note={`in ${count(data.libraries)} libraries`} />
        <Stat label="Files on disk" value={formatBytes(data.file_bytes)} note="with pages and extracted text" />
        <Stat
          label="Passages in the search index"
          value={data.vectors === null ? "Not reachable" : count(data.vectors)}
          note={data.search_model ?? undefined}
        />
        <Stat
          label="Being processed"
          value={count(data.running)}
          note={`${count(data.waiting)} waiting, usually ${duration(data.median_seconds)} for a document`}
        />
      </div>
      <section aria-labelledby="failures">
        <h2 id="failures" className="mb-2 font-semibold">
          Failed documents
        </h2>
        {data.failures.length === 0 ? (
          <div className="rounded-xl border">
            <Empty title="No document failed" />
          </div>
        ) : (
          <Table label="Failed documents" headings={["Document", "Library", "Step", "Reason", "Time"]}>
            {data.failures.map((job) => (
              <tr key={job.version}>
                <td className="font-medium">{job.title}</td>
                <td>
                  {job.library_name}
                  <span className="text-muted block text-[13px]">{job.owner_name}</span>
                </td>
                <td>{job.step_name}</td>
                <td>{job.error}</td>
                <td className="whitespace-nowrap">{formatDateTime(job.finished_at)}</td>
              </tr>
            ))}
          </Table>
        )}
      </section>
      <SettingsForm settings={data.settings} reranking={data.reranking_model} />
    </>
  );
}

const NUMBERS: { name: Exclude<keyof Settings, "expand_queries">; label: string; hint: string; min: number; max: number }[] = [
  { name: "candidates", label: "Passages found by a search", hint: "The reranker orders these.", min: 5, max: 100 },
  { name: "passages", label: "Passages given to the model", hint: "The best of the ones found.", min: 1, max: 30 },
  { name: "minimum_score", label: "Lowest score of the reranker", hint: "Passages below it are left out.", min: 0, max: 1 },
  { name: "part_tokens", label: "Size of a searched passage (tokens)", hint: "For documents added from now on.", min: 100, max: 1000 },
  { name: "section_tokens", label: "Size of a read section (tokens)", hint: "For documents added from now on.", min: 300, max: 6000 },
];

function SettingsForm({ settings, reranking }: { settings: Settings; reranking: string | null }) {
  const [form, setForm] = useState(settings);
  const client = useQueryClient();
  const toast = useToast();
  const save = useMutation({
    mutationFn: () => api("admin/knowledge/settings", "PATCH", form),
    onSuccess: () => {
      toast("The settings were saved.");
      return client.invalidateQueries({ queryKey: ["admin-knowledge"] });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <section aria-labelledby="search-settings">
      <h2 id="search-settings" className="mb-2 font-semibold">
        Search settings
      </h2>
      <form onSubmit={submit} className="space-y-4 rounded-xl border p-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <p className="text-muted">
          {reranking
            ? `Reranking uses ${reranking}.`
            : "No reranking model is set up, so the order of the search is used and the lowest score has no effect."}
        </p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {NUMBERS.map(({ name, label, hint, min, max }) => (
            <InputField
              key={name}
              label={label}
              hint={hint}
              type="number"
              required
              min={min}
              max={max}
              step={name === "minimum_score" ? "any" : 1}
              value={form[name]}
              error={fieldError(save.error, name)}
              onChange={(e) => setForm({ ...form, [name]: e.target.valueAsNumber })}
            />
          ))}
        </div>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="accent-accent size-4"
            checked={form.expand_queries}
            onChange={(e) => setForm({ ...form, expand_queries: e.target.checked })}
          />
          Let the model reword questions before a search. Better for follow-up questions, but slower.
        </label>
        <Button type="submit" variant="primary" busy={save.isPending}>
          Save settings
        </Button>
      </form>
    </section>
  );
}
