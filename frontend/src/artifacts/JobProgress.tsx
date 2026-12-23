import { LoaderCircle } from "lucide-react";

import { Button } from "@/ui/Button";
import { Notice } from "@/ui/State";

import type { useJob } from "./queries";

const WAITING = "Waiting for a free place";

/** What the server is doing, with what the model has written so far. */
export function JobProgress({ work, showText = true }: { work: ReturnType<typeof useJob>; showText?: boolean }) {
  const { job, error, busy, cancel } = work;
  if (error) return <Notice tone="danger">{error}</Notice>;
  if (!busy) return null;
  return (
    <div className="rounded-lg border p-3">
      <div className="flex items-center gap-2">
        <LoaderCircle className="text-accent size-4 shrink-0 animate-spin" aria-hidden />
        <p role="status" className="min-w-0 flex-1 truncate">
          {job?.status === "running" ? job.step || "Working" : WAITING}…
        </p>
        <Button size="sm" onClick={() => void cancel()}>
          Cancel
        </Button>
      </div>
      {showText && job?.partial && (
        <p className="text-muted mt-2 max-h-48 overflow-y-auto text-[13px] whitespace-pre-wrap">{job.partial}</p>
      )}
    </div>
  );
}
