import { useState } from "react";
import { useNavigate } from "react-router";

import { errorText } from "@/api/client";
import { useCan, useMe } from "@/auth/session";
import { Empty, Notice } from "@/ui/State";

import { Composer } from "./Composer";
import { type ChatLocationState, useAnswerOptions } from "./options";
import { useAsk } from "./queries";
import { useSourceChoice } from "./sources";

export function NewChatPage() {
  const me = useMe();
  const can = useCan();
  const navigate = useNavigate();
  const [isTemporary, setTemporary] = useState(false);
  const options = useAnswerOptions();
  const ask = useAsk();
  const sources = useSourceChoice();
  if (!can("chat.use")) {
    return <Empty title="Your account can read conversations but not start them." />;
  }
  const send = async (content: string) => {
    const { conversation } = await ask.mutateAsync({
      content,
      parent: null,
      isTemporary,
      model: options.model?.id ?? null,
      reasoning_level: options.level,
      sources: sources.value,
      mode: sources.mode,
    });
    navigate(`/c/${conversation.id}`, { state: { level: options.level, sources: sources.value, mode: sources.mode } satisfies ChatLocationState });
  };
  return (
    <div className="mx-auto flex h-full w-full max-w-3xl flex-col justify-center px-4 pb-[12dvh]">
      <h1 className="mb-6 text-center text-2xl font-semibold text-balance">
        What are you working on, {me.display_name}?
      </h1>
      <Composer
        {...options}
        sources={sources}
        busy={ask.isPending}
        answering={false}
        temporary={{ value: isTemporary, onChange: setTemporary }}
        onModel={options.setModel}
        onLevel={options.setLevel}
        onSend={send}
        onStop={() => {}}
      />
      <div className="mt-3 space-y-2">
        {isTemporary && (
          <p className="text-muted text-center text-[13px]">
            A temporary chat stays out of your history and is erased after a day.
          </p>
        )}
        {ask.isError && <Notice tone="danger">{errorText(ask.error)}</Notice>}
        {options.query.isError && <Notice tone="danger">{errorText(options.query.error)}</Notice>}
        {options.query.data?.length === 0 && (
          <Notice tone="warning">
            {can("models.manage")
              ? "No AI model is active yet. Register one under Administration, Models."
              : "No AI model is active yet. Ask your administrator to set one up."}
          </Notice>
        )}
        {options.model && !options.model.is_available && (
          <Notice tone="warning">{options.model.display_name} is not running at the moment.</Notice>
        )}
      </div>
    </div>
  );
}
