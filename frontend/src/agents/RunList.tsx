import { CircleAlert, CircleCheck, CircleHelp, CircleMinus, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { formatDateTime } from "@/ui/format";
import { Empty, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";

import { type RunBrief, type RunFilter, useRuns } from "./queries";

export function RunState({ run }: { run: RunBrief }) {
  const shown = {
    queued: { Icon: LoaderCircle, color: "text-muted animate-spin", text: "Waits for a free place" },
    running: { Icon: LoaderCircle, color: "text-accent animate-spin", text: run.step_text || "Working" },
    waiting:
      run.waiting_for === "parts"
        ? { Icon: LoaderCircle, color: "text-accent animate-spin", text: "Working on its parts" }
        : { Icon: CircleHelp, color: "text-warning", text: "Waits for you" },
    done: { Icon: CircleCheck, color: "text-accent", text: "Done" },
    failed: { Icon: CircleAlert, color: "text-danger", text: "Failed" },
    cancelled: { Icon: CircleMinus, color: "text-muted", text: "Cancelled" },
  }[run.status];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <shown.Icon className={`size-4 ${shown.color}`} aria-hidden />
      {shown.text}
    </span>
  );
}

/** Earlier and running work of the person. */
export function RunList({ filter, empty }: { filter: RunFilter; empty: string }) {
  const [page, setPage] = useState(1);
  return (
    <QueryState query={useRuns(filter, page)}>
      {(data) =>
        data.results.length === 0 ? (
          <div className="rounded-xl border border-dashed">
            <Empty title={empty} />
          </div>
        ) : (
          <>
            <ul className="divide-y rounded-xl border">
              {data.results.map((run) => (
                <li key={run.id}>
                  <Link to={`/runs/${run.id}`} className="hover:bg-hover flex items-center gap-3 px-3 py-2.5 max-sm:flex-wrap">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{run.title}</span>
                      <span className="text-muted block truncate text-[13px]">
                        {formatDateTime(run.created_at)}
                        {run.project_name && ` in ${run.project_name}`}
                      </span>
                    </span>
                    <span className="text-[13px]">
                      <RunState run={run} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            <Pager page={page} data={data} onChange={setPage} />
          </>
        )
      }
    </QueryState>
  );
}
