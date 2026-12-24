import { useQueryClient } from "@tanstack/react-query";
import { Bot, ChevronDown } from "lucide-react";
import { useEffect, useState } from "react";

import type { Schema } from "@/api/client";
import { Markdown } from "@/chat/Markdown";
import { cn } from "@/ui/cn";
import { LoadError, Loading } from "@/ui/State";

import { ApprovalCard } from "./ApprovalCard";
import { isWorking, type Run, useRun } from "./queries";
import { STATES, Steps } from "./Steps";

const nameOf = (run: Run) => [run.agent_name || "Choosing an agent", run.skill_name && `/${run.skill_name}`].filter(Boolean).join(" with ");

export function statusOf(run: Run): string {
  if (run.status === "queued") return "Waits for a free place";
  if (run.waiting_for === "approval") return "Paused until you answer";
  if (run.waiting_for === "parts") return "Several agents work on parts of this";
  return run.step_text ? `${run.step_text}…` : "Working…";
}

/** An answer that an agent still works on: its steps, its questions, and the text so far. */
export function RunLive({ id, conversationId }: { id: string; conversationId: string }) {
  const query = useRun(id);
  const run = query.data;
  const client = useQueryClient();
  const isOver = !!run && !isWorking(run);
  useEffect(() => {
    if (!isOver) return;
    // The chat shows the finished answer in the place of this one as soon as it has it.
    const load = () => {
      client.invalidateQueries({ queryKey: ["messages", conversationId] });
      client.invalidateQueries({ queryKey: ["conversations"] });
    };
    load();
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [client, conversationId, isOver]);
  if (!run) return query.error ? <LoadError error={query.error} onRetry={() => query.refetch()} /> : <Loading label="Starting" />;
  return (
    <div className="space-y-3">
      <p className="flex items-center gap-2 font-medium">
        <Bot className="text-accent size-4.5" aria-hidden />
        {nameOf(run)}
      </p>
      <Steps run={run} />
      {run.parts.length > 0 && (
        <ul aria-label="Parts" className="text-[13px]">
          {run.parts.map((part) => (
            <li key={part.id}>
              {part.title} <span className="text-muted">({part.agent_name})</span>
            </li>
          ))}
        </ul>
      )}
      {run.approvals.map((approval) => (
        <ApprovalCard key={approval.id} approval={approval} />
      ))}
      {run.partial && <Markdown text={run.partial} />}
      <p role="status" className="text-muted flex items-center gap-2 text-[13px]">
        <span className={cn("size-2 rounded-full", run.status === "waiting" ? "bg-warning" : "bg-accent animate-pulse")} aria-hidden />
        {statusOf(run)}
      </p>
    </div>
  );
}

/** The steps behind a finished answer. They are loaded when somebody wants to see them. */
export function RunDone({ id, changes }: { id: string; changes: Schema["AgentChange"][] }) {
  const [open, setOpen] = useState(false);
  const query = useRun(id, open);
  return (
    <div className="mb-3">
      <button
        type="button"
        aria-expanded={open}
        className="text-muted hover:text-ink flex items-center gap-1.5 text-[13px]"
        onClick={() => setOpen(!open)}
      >
        <Bot className="size-4" aria-hidden />
        How the agent worked
        <ChevronDown className={cn("size-3.5", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <div className="mt-2 space-y-2">
          {query.data ? (
            <>
              <p className="text-muted text-[13px]">{nameOf(query.data)}</p>
              {query.data.steps.length > 0 ? <Steps run={query.data} /> : <p className="text-[13px]">It answered without a tool.</p>}
            </>
          ) : query.error ? (
            <LoadError error={query.error} onRetry={() => query.refetch()} />
          ) : (
            <Loading />
          )}
        </div>
      )}
      {changes.length > 0 && <Changes changes={changes} />}
    </div>
  );
}

const ENDS: Partial<Record<Schema["AgentChange"]["status"], string>> = {
  declined: ", nothing was changed",
  refused: ", nothing was changed",
  interrupted: ", it is not known whether it was done",
};

/** The model can say that it saved something when it did not. This comes from the server. */
function Changes({ changes }: { changes: Schema["AgentChange"][] }) {
  return (
    <ul aria-label="What was changed" className="mt-2 space-y-1 text-[13px]">
      {changes.map(({ step, title, detail, status }) => {
        const { Icon, color, label } = STATES[status];
        return (
          <li key={step} className="flex items-start gap-1.5">
            <Icon className={`mt-0.5 size-3.5 shrink-0 ${color}`} aria-hidden />
            <span className="wrap-anywhere">
              {title}
              {detail && `: ${detail}`} <span className="text-muted">({label}
                {ENDS[status]})</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
