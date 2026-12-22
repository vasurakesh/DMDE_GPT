import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";

import { api, type Schema } from "@/api/client";
import { Badge } from "@/ui/Badge";
import { cn } from "@/ui/cn";
import { inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Empty, QueryState } from "@/ui/State";
import { Pager, Table } from "@/ui/Table";

const AREAS = [
  ["", "All actions"],
  ["auth.", "Signing in"],
  ["users.", "Accounts"],
  ["models.", "Models"],
  ["providers.", "Model servers"],
  ["chat.", "Chats"],
];

export function AuditPage() {
  const [action, setAction] = useState("");
  const [text, setText] = useState("");
  const [page, setPage] = useState(1);
  const actor = useDeferredValue(text.trim());
  const query = useQuery({
    queryKey: ["audit", action, actor, page],
    queryFn: () =>
      api<Schema["PaginatedAuditLogList"]>(
        `admin/audit?${new URLSearchParams({ action, actor, page: String(page) })}`,
      ),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <p className="text-muted mb-3">
        Entries cannot be changed or deleted. What people write in chats is not recorded here.
      </p>
      <div className="mb-3 flex flex-wrap gap-2">
        <select
          aria-label="Kind of action"
          className={cn(inputClass, "w-auto")}
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setPage(1);
          }}
        >
          {AREAS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <input
          type="search"
          aria-label="Username"
          placeholder="Username"
          className={`${inputClass} max-w-56`}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setPage(1);
          }}
        />
      </div>
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <Empty title="No entry matches" />
          ) : (
            <>
              <Table label="Audit log" headings={["Time", "User", "Action", "Result", "Address", "Details"]}>
                {data.results.map((entry) => (
                  <tr key={entry.seq}>
                    <td className="whitespace-nowrap">{formatDateTime(entry.created_at)}</td>
                    <td>{entry.actor_name || "None"}</td>
                    <td className="font-mono text-[13px]">{entry.action}</td>
                    <td>
                      <Badge tone={entry.success ? "good" : "bad"}>{entry.success ? "Done" : "Refused"}</Badge>
                    </td>
                    <td>{entry.ip_address ?? "Console"}</td>
                    <td className="text-muted max-w-md font-mono text-xs wrap-anywhere">
                      {Object.entries(entry.detail as Record<string, unknown>)
                        .map(([key, value]) => `${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`)
                        .join(", ")}
                    </td>
                  </tr>
                ))}
              </Table>
              <Pager page={page} data={data} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
