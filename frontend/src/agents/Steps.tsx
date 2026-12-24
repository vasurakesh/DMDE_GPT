import { Ban, Check, CircleHelp, FileText, LoaderCircle, TriangleAlert, X } from "lucide-react";
import { Link } from "react-router";

import type { Run, RunStep } from "./queries";

export const STATES: Record<RunStep["status"], { Icon: typeof Check; color: string; label: string }> = {
  asking: { Icon: CircleHelp, color: "text-warning", label: "Waits for your answer" },
  running: { Icon: LoaderCircle, color: "text-accent animate-spin", label: "Working" },
  done: { Icon: Check, color: "text-accent", label: "Done" },
  failed: { Icon: TriangleAlert, color: "text-warning", label: "Did not work" },
  refused: { Icon: Ban, color: "text-danger", label: "Not allowed" },
  declined: { Icon: X, color: "text-muted", label: "You did not allow it" },
  interrupted: { Icon: TriangleAlert, color: "text-warning", label: "Interrupted" },
};

/** What an agent did, one line for each step, with the documents that it opened. */
export function Steps({ run }: { run: Run }) {
  if (run.steps.length === 0) return null;
  return (
    <ol aria-label="Steps" className="space-y-2 border-l pl-4">
      {run.steps.map((step) => (
        <StepRow key={step.number} step={step} />
      ))}
    </ol>
  );
}

function StepRow({ step }: { step: RunStep }) {
  const { Icon, color, label } = STATES[step.status];
  const documents = step.documents as { id: string; title: string }[];
  return (
    <li className="text-[13px]">
      <div className="flex items-start gap-2">
        <Icon className={`mt-0.5 size-3.5 shrink-0 ${color}`} aria-hidden />
        <div className="min-w-0">
          <p className="wrap-anywhere">
            <span className="font-medium">{step.title}</span>
            {step.detail && <span className="text-muted">: {step.detail}</span>}
            <span className={step.status === "done" ? "sr-only" : "text-muted"}> ({label})</span>
          </p>
          {step.reason && <p className="text-muted wrap-anywhere">{step.reason}</p>}
          {documents.length > 0 && (
            <ul className="mt-1 flex flex-wrap gap-1">
              {documents.map((document) => (
                <li key={document.id} className="max-w-full">
                  <Link
                    to={`/knowledge/documents/${document.id}`}
                    className="bg-hover hover:text-accent flex max-w-full items-center gap-1 rounded px-1.5 py-0.5"
                  >
                    <FileText className="size-3 shrink-0" aria-hidden />
                    <span className="truncate">{document.title}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {step.artifact && (
            <Link to={`/artifacts/${step.artifact.id}`} className="text-accent hover:underline">
              {step.artifact.title}
            </Link>
          )}
          {step.output && (
            <pre className="bg-code mt-1 max-h-48 overflow-auto rounded border px-2 py-1.5 text-xs whitespace-pre-wrap">
              {step.output}
            </pre>
          )}
        </div>
      </div>
    </li>
  );
}
