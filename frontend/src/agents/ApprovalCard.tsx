import { ShieldQuestion } from "lucide-react";
import type { ReactNode } from "react";

import { errorText } from "@/api/client";
import { Button } from "@/ui/Button";
import { formatDateTime } from "@/ui/format";
import { Notice } from "@/ui/State";

import { type Approval, useChangeRun } from "./queries";

/** A question that an agent has to ask before it changes something. The answer counts for exactly this. */
export function ApprovalCard({ approval, children }: { approval: Approval; children?: ReactNode }) {
  const change = useChangeRun<Approval>();
  const decide = (approve: boolean) =>
    change.mutate({ path: `approvals/${approval.id}/decide`, body: { approve, digest: approval.digest } });
  const isStep = approval.tool === "ask_person";
  return (
    <section aria-label={approval.question} className="border-accent bg-raised rounded-xl border p-4">
      <div className="flex items-start gap-2.5">
        <ShieldQuestion className="text-accent mt-0.5 size-4.5 shrink-0" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="font-medium wrap-anywhere">{approval.question}</p>
          {children}
          {approval.preview && (
            <pre className="bg-code mt-2 max-h-60 overflow-auto rounded-lg border p-2.5 font-sans text-[13px] wrap-anywhere whitespace-pre-wrap">
              {approval.preview}
            </pre>
          )}
          {change.isError && (
            <div className="mt-2">
              <Notice tone="danger">{errorText(change.error)}</Notice>
            </div>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button variant="primary" size="sm" busy={change.isPending} onClick={() => decide(true)}>
              {isStep ? "Yes, go on" : "Allow this once"}
            </Button>
            <Button size="sm" disabled={change.isPending} onClick={() => decide(false)}>
              No
            </Button>
            <span className="text-muted text-[13px]">
              Nothing happens before you answer. Without an answer it counts as a no on {formatDateTime(approval.expires_at)}.
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
