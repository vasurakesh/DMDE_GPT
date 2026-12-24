import { BookmarkPlus, Check, Copy, RefreshCw } from "lucide-react";
import { useCallback, useDeferredValue, useMemo, useState } from "react";

import { RunDone, RunLive } from "@/agents/RunInChat";
import { OpenAsDocument } from "@/artifacts/OpenAsDocument";
import { useCan } from "@/auth/session";
import { KeepAnswerDialog } from "@/memory/KeepAnswerDialog";
import { IconButton } from "@/ui/IconButton";
import { Notice } from "@/ui/State";

import { type Citation, CitationList } from "./Citations";
import { Known } from "./Known";
import { Markdown, useCopy } from "./Markdown";
import { type Conversation, useStoreMessage } from "./queries";
import { Reasoning } from "./Reasoning";
import { useLiveAnswer } from "./stream";
import type { Message, Step } from "./tree";
import { Versions } from "./Versions";

interface Props {
  step: Step;
  conversation: Conversation;
  canAct: boolean;
  onRegenerate: () => void;
  onChoose: (id: string) => void;
  onCitation: (citation: Citation) => void;
}

const LEVELS: Record<string, string> = { fast: "Fast", balanced: "Balanced", deep: "Deep", maximum: "Maximum" };

const STEPS: Record<string, string> = { searching: "Searching the documents…", checking: "Checking the citations…" };

const GROUNDING: Record<string, string> = {
  weak: "Some citations may not support what the answer says. They are marked below.",
  uncited: "This answer names no source. Check it against the documents before you rely on it.",
};

export function LiveAnswerView(props: { message: Message; conversationId: string }) {
  const { run } = props.message;
  if (!run) return <WrittenAnswer {...props} />;
  return (
    <article aria-label="Answer" aria-busy="true">
      <RunLive id={run} conversationId={props.conversationId} />
    </article>
  );
}

function WrittenAnswer({ message, conversationId }: { message: Message; conversationId: string }) {
  const store = useStoreMessage(conversationId);
  const { answer, connected } = useLiveAnswer(message.id, store);
  const content = useDeferredValue(answer.content);
  let status = "";
  if (!connected) status = "Connection lost. Reconnecting…";
  else if (answer.queuePosition) status = `Waiting for the model. Your place in line: ${answer.queuePosition}`;
  else if (answer.step) status = STEPS[answer.step] ?? "";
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

export function AnswerView({ step, conversation, canAct, onRegenerate, onChoose, onCitation }: Props) {
  const { message } = step;
  const { copied, copy } = useCopy();
  const [keeping, setKeeping] = useState(false);
  const project = conversation.project ?? null;
  const canMake = useCan()("artifacts.use");
  const { citations } = message;
  const numbers = useMemo(() => citations.filter((c) => c.is_available).map((c) => c.number), [citations]);
  const openNumber = useCallback(
    (number: number) => {
      const citation = citations.find((c) => c.number === number);
      if (citation) onCitation(citation);
    },
    [citations, onCitation],
  );
  const details = [message.model_name, LEVELS[message.reasoning_level ?? ""]].filter(Boolean).join(", ");
  return (
    <article aria-label="Answer">
      {message.run && <RunDone id={message.run} changes={message.changes} />}
      <Reasoning text={message.reasoning} thinking={false} />
      {message.content && <Markdown text={message.content} citations={numbers} onCitation={openNumber} />}
      <CitationList citations={citations} onOpen={onCitation} />
      <div className="mt-3 space-y-2 empty:hidden">
        {message.status === "failed" && <Notice tone="danger">{message.error || "The answer failed."}</Notice>}
        {message.status === "stopped" && <p className="text-muted text-[13px]">You stopped this answer.</p>}
        {message.status === "complete" && GROUNDING[message.grounding] && (
          <Notice tone="warning">{GROUNDING[message.grounding]}</Notice>
        )}
        {message.sources_partial && (
          <p className="text-muted text-[13px]">
            The documents are too long to be read at once, so this answer uses the parts that fit the question best.
          </p>
        )}
        {message.hit_length_limit && (
          <Notice tone="warning">The answer reached the length limit of this model. Ask it to continue.</Notice>
        )}
        {message.context_trimmed && (
          <Notice tone="warning">
            This conversation is longer than the model can read at once, so its oldest messages were left out.
          </Notice>
        )}
      </div>
      <div className="mt-2 -ml-2 flex flex-wrap items-center">
        <Versions step={step} onChoose={onChoose} />
        {message.content && (
          <IconButton label={copied ? "Copied" : "Copy answer"} onClick={() => copy(message.content)}>
            {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
          </IconButton>
        )}
        {canAct && message.content && !conversation.is_temporary && (
          <IconButton label="Keep as a note" onClick={() => setKeeping(true)}>
            <BookmarkPlus className="size-4" />
          </IconButton>
        )}
        {canMake && message.content && message.status !== "failed" && !conversation.is_temporary && (
          <OpenAsDocument title={conversation.title ?? ""} text={message.content} citations={citations} project={project} />
        )}
        {canAct && (
          <IconButton label="Answer again with the chosen model" onClick={onRegenerate}>
            <RefreshCw className="size-4" />
          </IconButton>
        )}
        <span className="text-muted ml-2 text-[13px]">{details}</span>
        <Known message={message} project={project} />
      </div>
      {keeping && (
        <KeepAnswerDialog
          message={message}
          suggestedTitle={conversation.title ?? ""}
          project={project}
          onClose={() => setKeeping(false)}
        />
      )}
    </article>
  );
}
