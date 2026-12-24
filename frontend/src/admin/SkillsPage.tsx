import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, errorText, type Schema } from "@/api/client";
import { useChangeSkill, type SkillVersion } from "@/skills/queries";
import { VersionView } from "@/skills/VersionView";
import { Button } from "@/ui/Button";
import { Field, inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Pager, Table } from "@/ui/Table";
import { useToast } from "@/ui/Toast";

type Pending = Schema["PendingSkill"];

export function SkillsPage() {
  return (
    <div className="space-y-10">
      <Reviews />
      <AllSkills />
      <Executions />
    </div>
  );
}

function Reviews() {
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ["skills", "pending", page],
    queryFn: () => api<Schema["PaginatedPendingSkillList"]>(`admin/skills/pending?page=${page}`),
  });
  return (
    <section aria-labelledby="reviews">
      <h2 id="reviews" className="mb-1 font-semibold">
        Waiting for a review
      </h2>
      <p className="text-muted mb-3">
        Read the instructions and the scripts, and compare them with the description. After your approval people can use exactly this package.
      </p>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <div className="rounded-xl border">
              <Empty title="No skill waits for a review" />
            </div>
          ) : (
            <>
              <ul className="space-y-3">
                {data.results.map((version) => (
                  <li key={version.id} className="rounded-xl border p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">
                          {version.skill_name} <span className="text-muted font-normal">version {version.number}</span>
                        </p>
                        <p className="text-muted text-[13px]">
                          {version.origin === "imported" ? "From a ZIP file, by" : "By"} {version.owner_name},{" "}
                          {formatDateTime(version.created_at)}
                        </p>
                        <p className="mt-1 wrap-anywhere">{version.description}</p>
                      </div>
                      <Button size="sm" aria-expanded={open === version.id} onClick={() => setOpen(open === version.id ? null : version.id)}>
                        {open === version.id ? "Close" : "Review"}
                      </Button>
                    </div>
                    {open === version.id && <Review version={version} />}
                  </li>
                ))}
              </ul>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </section>
  );
}

function Review({ version }: { version: Pending }) {
  const [note, setNote] = useState("");
  const change = useChangeSkill<SkillVersion>();
  const toast = useToast();
  const base = `admin/skill-versions/${version.id}`;
  const decide = (approve: boolean) =>
    change.mutate(
      { path: `${base}/review`, method: "POST", body: { approve, note, sha256: version.sha256 } },
      { onSuccess: () => toast(approve ? `${version.skill_name} can be used now.` : `${version.skill_name} was not approved.`) },
    );
  return (
    <div className="mt-4 space-y-5 border-t pt-4">
      <VersionView version={version} base={base} />
      {change.isError && <Notice tone="danger">{errorText(change.error)}</Notice>}
      <Field label="Note to the author" hint="Needed if you do not approve it.">
        {(props) => <textarea {...props} rows={2} maxLength={1000} className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />}
      </Field>
      <div className="flex gap-2">
        <Button variant="primary" busy={change.isPending} onClick={() => decide(true)}>
          Approve
        </Button>
        <Button disabled={change.isPending || !note.trim()} onClick={() => decide(false)}>
          Do not approve
        </Button>
      </div>
    </div>
  );
}

function AllSkills() {
  const [page, setPage] = useState(1);
  const toast = useToast();
  const change = useChangeSkill<unknown>();
  const query = useQuery({
    queryKey: ["skills", "admin", page],
    queryFn: () => api<Schema["PaginatedSkillList"]>(`admin/skills?page=${page}`),
  });
  return (
    <section aria-labelledby="all">
      <h2 id="all" className="mb-2 font-semibold">
        Approved skills
      </h2>
      <QueryState query={query}>
        {(data) => (
          <>
            <Table label="Approved skills" headings={["Skill", "Owner", "State", "Actions"]}>
              {data.results.map((skill) => (
                <tr key={skill.id}>
                  <td>
                    <span className="font-medium">{skill.name}</span>
                    <span className="text-muted line-clamp-2 text-[13px]">{skill.description}</span>
                  </td>
                  <td>{skill.is_builtin ? "DMDEGPT" : skill.owner_name}</td>
                  <td>{skill.is_enabled ? "On" : "Off"}</td>
                  <td>
                    <Button
                      size="sm"
                      disabled={change.isPending}
                      aria-label={`${skill.is_enabled ? "Turn off" : "Turn on"} ${skill.name}`}
                      onClick={() =>
                        change.mutate(
                          { path: `admin/skills/${skill.id}`, method: "PATCH", body: { is_enabled: !skill.is_enabled } },
                          { onError: (error) => toast(errorText(error), true) },
                        )
                      }
                    >
                      {skill.is_enabled ? "Turn off" : "Turn on"}
                    </Button>
                  </td>
                </tr>
              ))}
            </Table>
            <Pager page={page} data={data} onChange={setPage} />
          </>
        )}
      </QueryState>
    </section>
  );
}

const OUTCOMES = { done: "Done", failed: "Failed", stopped: "Stopped at a limit" };

function Executions() {
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["skills", "executions", page],
    queryFn: () => api<Schema["PaginatedSkillExecutionList"]>(`admin/skills/executions?page=${page}`),
  });
  return (
    <section aria-labelledby="used">
      <h2 id="used" className="mb-2 font-semibold">
        How skills were used
      </h2>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <div className="rounded-xl border">
              <Empty title="No skill has been used yet" />
            </div>
          ) : (
            <>
              <Table label="How skills were used" headings={["Time", "Person", "Skill", "Script", "Result"]}>
                {data.results.map((one) => (
                  <tr key={one.id}>
                    <td className="whitespace-nowrap">{formatDateTime(one.created_at)}</td>
                    <td>{one.user_name}</td>
                    <td>
                      {one.skill} <span className="text-muted">v{one.number}</span>
                    </td>
                    <td className="font-mono text-[13px]">{one.script || "None"}</td>
                    <td>
                      {OUTCOMES[one.outcome as keyof typeof OUTCOMES]}
                      {one.duration_ms !== null && one.script && <span className="text-muted">, {(one.duration_ms / 1000).toFixed(1)} s</span>}
                    </td>
                  </tr>
                ))}
              </Table>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </section>
  );
}
