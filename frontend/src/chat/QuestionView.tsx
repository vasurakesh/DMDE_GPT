import { Pencil } from "lucide-react";
import { useState } from "react";

import { Button } from "@/ui/Button";
import { inputClass } from "@/ui/Field";
import { IconButton } from "@/ui/IconButton";

import { AskedSources } from "./SourceBar";
import { toSources } from "./sources";
import type { Step } from "./tree";
import { Versions } from "./Versions";

interface Props {
  step: Step;
  canAct: boolean;
  onEdit: (content: string) => Promise<unknown>;
  onChoose: (id: string) => void;
}

export function QuestionView({ step, canAct, onEdit, onChoose }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const sources = toSources(step.message.sources);
  if (draft !== null) {
    return (
      <form
        className="space-y-2"
        onSubmit={(event) => {
          event.preventDefault();
          onEdit(draft).then(
            () => setDraft(null),
            () => {},
          );
        }}
      >
        <textarea
          aria-label="Edit your message"
          autoFocus
          rows={Math.min(12, draft.split("\n").length + 1)}
          className={`${inputClass} text-[15px]`}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Escape" && setDraft(null)}
        />
        <div className="flex justify-end gap-2">
          <Button onClick={() => setDraft(null)}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!draft.trim()}>
            Send
          </Button>
        </div>
      </form>
    );
  }
  return (
    <article aria-label="Your message" className="group flex flex-col items-end">
      <div className="bg-hover max-w-[85%] rounded-2xl rounded-br-md px-4 py-2.5 text-[15px] leading-relaxed wrap-anywhere whitespace-pre-wrap">
        {step.message.content}
      </div>
      {sources && <AskedSources sources={sources} />}
      <div className="mt-1 flex items-center">
        <Versions step={step} onChoose={onChoose} />
        {canAct && (
          <IconButton
            label="Edit message"
            className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100"
            onClick={() => setDraft(step.message.content)}
          >
            <Pencil className="size-4" />
          </IconButton>
        )}
      </div>
    </article>
  );
}
