import { Plus, Workflow as WorkflowIcon } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { RunList } from "@/agents/RunList";
import { Button } from "@/ui/Button";
import { Empty, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";

import { useWorkflows } from "./queries";

export function WorkflowsPage() {
  return (
    <>
      <p className="text-muted mb-4">
        A workflow is a series of steps that agents carry out in the order you draw: one after another, side by side, or only if something is
        true.
      </p>
      <WorkflowList canCreate />
      <section aria-labelledby="runs" className="mt-10">
        <h2 id="runs" className="mb-2 font-semibold">
          Your runs
        </h2>
        <RunList filter={{ kind: "workflow" }} empty="Your runs will be listed here" />
      </section>
    </>
  );
}

export function WorkflowList({ project, canCreate }: { project?: string; canCreate: boolean }) {
  const [page, setPage] = useState(1);
  const navigate = useNavigate();
  return (
    <>
      {canCreate && (
        <div className="mb-3 flex justify-end">
          <Button variant="primary" onClick={() => navigate(`/workflows/new${project ? `?project=${project}` : ""}`)}>
            <Plus className="size-4" aria-hidden />
            New workflow
          </Button>
        </div>
      )}
      <QueryState query={useWorkflows(project, page)}>
        {(data) =>
          data.results.length === 0 ? (
            <div className="rounded-xl border border-dashed">
              <Empty title="There is no workflow yet">
                {canCreate && "For example: gather facts, draft a letter, ask you, and save it."}
              </Empty>
            </div>
          ) : (
            <>
              <ul aria-label="Workflows" className="divide-y rounded-xl border">
                {data.results.map((workflow) => (
                  <li key={workflow.id}>
                    <Link to={`/workflows/${workflow.id}`} className="hover:bg-hover flex items-center gap-3 px-3 py-3">
                      <WorkflowIcon className="text-accent size-4.5 shrink-0" aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{workflow.name}</span>
                        <span className="text-muted block truncate text-[13px]">
                          {workflow.description || `By ${workflow.owner_name}`}
                          {!project && workflow.project_name && ` (${workflow.project_name})`}
                        </span>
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
    </>
  );
}
