import { LoaderCircle } from "lucide-react";

import { Badge } from "@/ui/Badge";

import type { Version } from "./queries";

/** Where a version is on its way into the search. */
export function Status({ version }: { version: Version }) {
  const { job } = version;
  if (version.status === "ready") return <Badge tone="good">Ready</Badge>;
  if (version.status === "failed") {
    return (
      <div>
        <Badge tone="bad">Failed</Badge>
        <p className="text-muted max-w-72 text-[13px]">{job.error}</p>
      </div>
    );
  }
  const waiting = job.status === "queued";
  const percent = !waiting && job.progress > 0 && job.progress < 100 ? ` ${job.progress}%` : "";
  return (
    <div>
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
        <LoaderCircle className={`text-accent size-4 ${waiting ? "" : "animate-spin"}`} aria-hidden />
        {waiting ? "Waiting" : `${job.step_name}${percent}`}
      </span>
      {waiting && job.error && <p className="text-muted max-w-72 text-[13px]">{job.error}</p>}
    </div>
  );
}
