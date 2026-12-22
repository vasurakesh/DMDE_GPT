import { ArrowDown } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "react-router";

import { errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import { IconButton } from "@/ui/IconButton";
import { LoadError, Loading, Notice } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { AnswerView, LiveAnswerView } from "./AnswerView";
import { Composer } from "./Composer";
import { useAnswerOptions } from "./options";
import {
  type Conversation,
  useAsk,
  useConversation,
  useMessages,
  useRegenerate,
  useStop,
  useUpdateConversation,
} from "./queries";
import { QuestionView } from "./QuestionView";
import { currentBranch, isActive, type Message, newestLeaf } from "./tree";

export function ChatPage() {
  const { id = "" } = useParams();
  const conversation = useConversation(id);
  const messages = useMessages(id);
  const error = conversation.error ?? messages.error;
  if (conversation.data && messages.data) {
    return <Chat key={id} conversation={conversation.data} messages={messages.data} />;
  }
  if (error) {
    const retry = () => Promise.all([conversation.refetch(), messages.refetch()]);
    return <LoadError error={error} onRetry={retry} />;
  }
  return <Loading label="Opening the conversation" />;
}

/** Follow the end of the page, unless the reader has scrolled up. */
function useFollowEnd() {
  const scroller = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const [atEnd, setAtEnd] = useState(true);
  const toEnd = useCallback(() => {
    following.current = true;
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight });
  }, []);
  useEffect(() => {
    if (!content.current) return;
    const observer = new ResizeObserver(() => following.current && toEnd());
    observer.observe(content.current);
    return () => observer.disconnect();
  }, [toEnd]);
  const onScroll = () => {
    const box = scroller.current;
    if (!box) return;
    following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    setAtEnd(following.current);
  };
  return { scroller, content, atEnd, toEnd, onScroll };
}

function Chat({ conversation, messages }: { conversation: Conversation; messages: Message[] }) {
  const canUse = useCan()("chat.use");
  const toast = useToast();
  const steps = currentBranch(messages, conversation.current_message);
  const last = steps.at(-1)?.message;
  const active = messages.find(isActive);
  const options = useAnswerOptions(last?.model);
  const ask = useAsk();
  const regenerate = useRegenerate(conversation.id);
  const update = useUpdateConversation();
  const stop = useStop();
  const view = useFollowEnd();

  const next = { model: options.model?.id ?? null, reasoning_level: options.level };
  const send = (content: string, parent: string | null) => {
    view.toEnd();
    return ask.mutateAsync({ conversationId: conversation.id, content, parent, ...next });
  };
  const choose = (version: string) =>
    update.mutate(
      { id: conversation.id, current_message: newestLeaf(messages, version) },
      { onError: (error) => toast(errorText(error), true) },
    );
  const error = ask.error ?? regenerate.error ?? stop.error;
  const canAct = canUse && !active;
  return (
    <div className="flex h-full flex-col">
      <div ref={view.scroller} onScroll={view.onScroll} className="min-h-0 flex-1 overflow-y-auto">
        <div ref={view.content} className="mx-auto max-w-3xl space-y-6 px-4 py-6">
          {conversation.is_temporary && (
            <p className="text-muted text-center text-[13px]">Temporary chat. It is erased after a day.</p>
          )}
          {steps.map((step) => {
            const { message } = step;
            if (message.role === "user") {
              return (
                <QuestionView
                  key={message.id}
                  step={step}
                  canAct={canAct}
                  onEdit={(content) => send(content, message.parent ?? null)}
                  onChoose={choose}
                />
              );
            }
            if (isActive(message)) {
              return <LiveAnswerView key={message.id} message={message} conversationId={conversation.id} />;
            }
            return (
              <AnswerView
                key={message.id}
                step={step}
                canAct={canAct}
                onRegenerate={() => regenerate.mutate({ messageId: message.id, ...next })}
                onChoose={choose}
              />
            );
          })}
        </div>
      </div>
      <div className="relative mx-auto w-full max-w-3xl px-4 pb-4">
        {!view.atEnd && (
          <IconButton
            label="Go to the end"
            variant="secondary"
            className="absolute -top-11 left-1/2 -translate-x-1/2 rounded-full shadow"
            onClick={view.toEnd}
          >
            <ArrowDown className="size-4" />
          </IconButton>
        )}
        {error && (
          <div className="mb-2">
            <Notice tone="danger">{errorText(error)}</Notice>
          </div>
        )}
        {canUse ? (
          <Composer
            {...options}
            busy={ask.isPending || regenerate.isPending}
            answering={!!active}
            onModel={options.setModel}
            onLevel={options.setLevel}
            onSend={(content) => send(content, last?.id ?? null)}
            onStop={() => active && stop.mutate(active.id)}
          />
        ) : (
          <p className="text-muted text-center">Your account can read conversations but not add to them.</p>
        )}
        <p className="text-muted mt-2 text-center text-xs">AI can be wrong. Check important facts.</p>
      </div>
    </div>
  );
}
