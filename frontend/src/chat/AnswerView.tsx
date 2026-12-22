import { Check, Copy, RefreshCw } from "lucide-react";
import { useDeferredValue } from "react";

import { IconButton } from "@/ui/IconButton";
import { Notice } from "@/ui/State";

import { Markdown, useCopy } from "./Markdown";
import { useStoreMessage } from "./queries";
import { Reasoning } from "./Reasoning";
import { useLiveAnswer } from "./stream";
import type { Message, Step } from "./tree";
import { Versions } from "./Versions";

interface Props {
  step: Step;
  conversationId: string;
  canAct: boolean;
  onRegenerate: () => void;
  onChoose: (id: string) => void;
}

const LEVELS: Record<string, string> = { fast: "Fast", balanced: "Balanced", deep: "Deep", maximum: "Maximum" };

export function LiveAnswerView({ message, conversationId }: { message: Message; conversationId: string }) {
  const store = useStoreMessage(conversationId);
  const { answer, connected } = useLiveAnswer(message.id, store);
  const content = useDeferredValue(answer.content);
  let status = "";
  if (!connected) status = "Connection lost. Reconnecting…";
  else if (answer.queuePosition) status = `Waiting for the model. Your place in line: ${answer.queuePosition}`;
  else if (!content && !answer.reasoning) status = "Preparing the model…";
  return (
    <article aria-label="Answer" aria-busy="true">
      <Reasoning text={answer.reasoning} thinking={!content} />
      {content && <Markdown text={content} />}
      <p role="status" className="text-muted mt-2 flex min-h-5 items-center gap-2 text-[13px]">
        {status && <span className="bg-accent size-2 animate-pulse rounded-full" aria-hidden />}
        {status}
      </p>
    </article>
  );
}

export function AnswerView({ step, canAct, onRegenerate, onChoose }: Omit<Props, "conversationId">) {
  const { message } = step;
  const { copied, copy } = useCopy();
  const details = [message.model_name, LEVELS[message.reasoning_level ?? ""]].filter(Boolean).join(", ");
  return (
    <article aria-label="Answer">
      <Reasoning text={message.reasoning} thinking={false} />
      {message.content && <Markdown text={message.content} />}
      <div className="mt-3 space-y-2 empty:hidden">
        {message.status === "failed" && <Notice tone="danger">{message.error || "The answer failed."}</Notice>}
        {message.status === "stopped" && <p className="text-muted text-[13px]">You stopped this answer.</p>}
        {message.hit_length_limit && (
          <Notice tone="warning">The answer reached the length limit of this model. Ask it to continue.</Notice>
        )}
        {message.context_trimmed && (
          <Notice tone="warning">
            This conversation is longer than the model can read at once, so its oldest messages were left out.
          </Notice>
        )}
      </div>
      <div className="mt-2 -ml-2 flex items-center">
        <Versions step={step} onChoose={onChoose} />
        {message.content && (
          <IconButton label={copied ? "Copied" : "Copy answer"} onClick={() => copy(message.content)}>
            {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
          </IconButton>
        )}
        {canAct && (
          <IconButton label="Answer again with the chosen model" onClick={onRegenerate}>
            <RefreshCw className="size-4" />
          </IconButton>
        )}
        <span className="text-muted ml-2 text-[13px]">{details}</span>
      </div>
    </article>
  );
}
