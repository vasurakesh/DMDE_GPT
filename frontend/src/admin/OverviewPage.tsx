import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";

import { api, type Schema } from "@/api/client";
import { Badge } from "@/ui/Badge";
import { formatBytes } from "@/ui/format";
import { Empty, QueryState } from "@/ui/State";
import { Table } from "@/ui/Table";

const UsageChart = lazy(() => import("./UsageChart"));

export function OverviewPage() {
  const query = useQuery({
    queryKey: ["overview"],
    queryFn: () => api<Schema["Overview"]>("admin/overview"),
    refetchInterval: 10_000,
  });
  return <QueryState query={query}>{(data) => <Overview data={data} />}</QueryState>;
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="bg-raised rounded-xl border p-4">
      <p className="text-muted text-[13px]">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {note && <p className="text-muted mt-0.5 text-[13px]">{note}</p>}
    </div>
  );
}

function Meter({ label, used, total }: { label: string; used: number; total: number }) {
  const percent = Math.round((used / total) * 100);
  return (
    <div>
      <div className="mb-1.5 flex justify-between">
        <span>{label}</span>
        <span className="text-muted">
          {formatBytes(used)} of {formatBytes(total)}
        </span>
      </div>
      <div
        role="meter"
        aria-label={label}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="bg-hover h-2 overflow-hidden rounded-full"
      >
        <div className={`h-full rounded-full ${percent >= 90 ? "bg-danger" : "bg-accent"}`} style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

function Overview({ data }: { data: Schema["Overview"] }) {
  const { host } = data;
  const count = (value: number) => value.toLocaleString();
  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Answers in 24 hours" value={count(data.requests_24h)} note={`${count(data.failed_24h)} failed`} />
        <Stat label="Tokens in 24 hours" value={count(data.tokens_24h)} />
        <Stat label="Answers being written" value={count(data.running)} note={`${count(data.queued)} waiting`} />
        <Stat label="People active now" value={count(data.users_active_now)} note={`of ${count(data.users_total)} accounts`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-labelledby="services">
          <h2 id="services" className="mb-2 font-semibold">
            Services
          </h2>
          <Table label="Services" headings={["Service", "State"]}>
            {data.services.map((service) => (
              <tr key={service.name}>
                <td>{service.name}</td>
                <td>
                  <Badge tone={service.healthy ? "good" : "bad"}>{service.healthy ? "Working" : "Not working"}</Badge>
                  {service.detail && <span className="text-muted ml-2">{service.detail}</span>}
                </td>
              </tr>
            ))}
          </Table>
        </section>
        <section aria-labelledby="server">
          <h2 id="server" className="mb-2 font-semibold">
            Server
          </h2>
          <div className="space-y-4 rounded-xl border p-4">
            <Meter label="Memory" used={host.memory_used_bytes} total={host.memory_total_bytes} />
            <Meter label="Disk" used={host.disk_used_bytes} total={host.disk_total_bytes} />
            <dl className="grid grid-cols-2 gap-y-2 [&_dd]:text-right [&_dt]:text-muted">
              <dt>Processor</dt>
              <dd>{Math.round(host.cpu_percent)}%</dd>
              <dt>Database size</dt>
              <dd>{formatBytes(host.database_bytes)}</dd>
              {data.loaded_models.map((model) => (
                <div key={model.name} className="contents">
                  <dt>Loaded: {model.name}</dt>
                  <dd>
                    {model.memory_bytes ? formatBytes(model.memory_bytes) : "Size unknown"}
                    {!!model.gpu_memory_bytes && `, ${formatBytes(model.gpu_memory_bytes)} of it on the accelerator`}
                  </dd>
                </div>
              ))}
              <dt>DMDEGPT version</dt>
              <dd>{data.version}</dd>
            </dl>
          </div>
        </section>
      </div>
      <section aria-labelledby="usage">
        <h2 id="usage" className="mb-2 font-semibold">
          Answers per day
        </h2>
        <div className="h-60 rounded-xl border p-4">
          {data.daily.length > 0 ? (
            <Suspense>
              <UsageChart days={data.daily} />
            </Suspense>
          ) : (
            <Empty title="No answers in the last 14 days" />
          )}
        </div>
      </section>
      {data.models.length > 0 && (
        <section aria-labelledby="by-model">
          <h2 id="by-model" className="mb-2 font-semibold">
            Models in the last 24 hours
          </h2>
          <Table
            label="Models in the last 24 hours"
            headings={["Model", "Answers", "Tokens read", "Tokens written", "Median time to first word"]}
          >
            {data.models.map((row) => (
              <tr key={row.model} className="tabular-nums">
                <td>{row.model}</td>
                <td>{count(row.requests)}</td>
                <td>{count(row.tokens_in)}</td>
                <td>{count(row.tokens_out)}</td>
                <td>{row.median_first_token_ms === null ? "None" : `${(row.median_first_token_ms / 1000).toFixed(1)} s`}</td>
              </tr>
            ))}
          </Table>
        </section>
      )}
    </div>
  );
}
