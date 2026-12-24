import { Link } from "react-router";

import { Empty, QueryState } from "@/ui/State";

import { ApprovalCard } from "./ApprovalCard";
import { useApprovals } from "./queries";

/** Every question that waits for the person, whatever it belongs to. */
export function ApprovalsPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <h1 className="text-xl font-semibold">Waiting for you</h1>
      <p className="text-muted mb-4">An agent asks before it changes, deletes or shares something.</p>
      <QueryState query={useApprovals()}>
        {(approvals) =>
          approvals.length === 0 ? (
            <div className="rounded-xl border border-dashed">
              <Empty title="Nothing waits for your answer" />
            </div>
          ) : (
            <ul className="space-y-3">
              {approvals.map((approval) => (
                <li key={approval.id}>
                  <ApprovalCard approval={approval}>
                    <p className="text-muted text-[13px]">
                      Asked in{" "}
                      <Link to={`/runs/${approval.run}`} className="text-accent hover:underline">
                        {approval.run_title}
                      </Link>
                    </p>
                  </ApprovalCard>
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </div>
  );
}
