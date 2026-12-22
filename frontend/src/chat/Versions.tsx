import { ChevronLeft, ChevronRight } from "lucide-react";

import { IconButton } from "@/ui/IconButton";

import type { Step } from "./tree";

export function Versions({ step, onChoose }: { step: Step; onChoose: (id: string) => void }) {
  const { message, versions } = step;
  const index = versions.findIndex((v) => v.id === message.id);
  if (versions.length < 2) return null;
  const previous = versions[index - 1];
  const next = versions[index + 1];
  return (
    <div className="text-muted flex items-center text-[13px] tabular-nums">
      <IconButton label="Earlier version" disabled={!previous} onClick={() => previous && onChoose(previous.id)}>
        <ChevronLeft className="size-4" />
      </IconButton>
      {index + 1} / {versions.length}
      <IconButton label="Later version" disabled={!next} onClick={() => next && onChoose(next.id)}>
        <ChevronRight className="size-4" />
      </IconButton>
    </div>
  );
}
