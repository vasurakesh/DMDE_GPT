import { Handle, type NodeProps, Position } from "@xyflow/react";
import { Bot, CircleCheck, CircleDashed, Flag, GitBranch, LoaderCircle, Play, ShieldQuestion } from "lucide-react";
import { createContext, useContext } from "react";

import type { Run } from "@/agents/queries";
import { cn } from "@/ui/cn";

import { KIND_NAMES, type NodeKind, type Step, titleOf } from "./graph";

export const KIND_ICONS: Record<NodeKind, typeof Bot> = {
  input: Play,
  agent: Bot,
  condition: GitBranch,
  approval: ShieldQuestion,
  output: Flag,
};

/** How far each step of a run is. Empty in the editor. */
export const Progress = createContext<Run["nodes"] | null>(null);

function summary({ type, data }: Pick<Step, "type" | "data">): string {
  if (type === "input") return data.fields?.map((field) => field.label).join(", ") || "Nothing to fill in";
  if (type === "agent") return data.task || "No task yet";
  if (type === "condition") return data.test === "empty" ? "Is it empty?" : data.value || "No condition yet";
  if (type === "approval") return data.question || "No question yet";
  return data.save ? "Saved as a document" : "Shown in the run";
}

const HANDLE = "!size-3 !rounded-full !border-2 !border-(--canvas) !bg-(--accent)";

export function StepNode({ id, type, data, selected, isConnectable }: NodeProps<Step>) {
  const kind = type as NodeKind;
  const Icon = KIND_ICONS[kind];
  const progress = useContext(Progress);
  const state = progress?.[id]?.status;
  return (
    <div
      className={cn(
        "bg-raised w-56 rounded-xl border p-3 text-left text-[13px] shadow-sm",
        selected && "border-accent ring-accent ring-1",
        state === "active" && "border-accent",
        progress && (!state || state === "skipped") && "opacity-60",
      )}
    >
      {kind !== "input" && <Handle type="target" position={Position.Top} className={HANDLE} isConnectable={isConnectable} />}
      <p className="flex items-center gap-2 font-medium">
        <Icon className="text-accent size-4 shrink-0" aria-hidden />
        <span className="min-w-0 flex-1 truncate">{titleOf({ id, type: kind, data })}</span>
        {state === "done" && <CircleCheck className="text-accent size-4" aria-label="Done" />}
        {state === "active" && <LoaderCircle className="text-accent size-4 animate-spin" aria-label="Working" />}
        {progress && !state && <CircleDashed className="text-muted size-4" aria-label="Not started" />}
        {state === "skipped" && <span className="text-muted">skipped</span>}
      </p>
      {data.title && <p className="text-muted text-xs">{KIND_NAMES[kind]}</p>}
      <p className="text-muted mt-1 line-clamp-2 wrap-anywhere">{summary({ type: kind, data })}</p>
      {kind === "condition" ? (
        <>
          <Handle id="yes" type="source" position={Position.Bottom} style={{ left: "25%" }} className={HANDLE} isConnectable={isConnectable} />
          <Handle id="no" type="source" position={Position.Bottom} style={{ left: "75%" }} className={HANDLE} isConnectable={isConnectable} />
          <p className="text-muted mt-1 flex justify-around text-xs" aria-hidden>
            <span>yes</span>
            <span>no</span>
          </p>
        </>
      ) : (
        kind !== "output" && <Handle type="source" position={Position.Bottom} className={HANDLE} isConnectable={isConnectable} />
      )}
    </div>
  );
}

export const nodeTypes = { input: StepNode, agent: StepNode, condition: StepNode, approval: StepNode, output: StepNode };
