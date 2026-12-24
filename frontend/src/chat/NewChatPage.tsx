import { useState } from "react";
import { useNavigate } from "react-router";

import { useAgentChoice } from "@/agents/choice";
import { errorText } from "@/api/client";
import { useCan, useMe } from "@/auth/session";
import type { ProjectDetail } from "@/projects/queries";
import { Empty, Notice } from "@/ui/State";

import { Composer } from "./Composer";
import { type ChatLocationState, useAnswerOptions } from "./options";
import { useAsk } from "./queries";
import { EVERYTHING, useSourceChoice } from "./sources";

export function NewChatPage() {
  const me = useMe();
  if (!useCan()("chat.use")) {
    return <Empty title="Your account can read conversations but not start them." />;
  }
  return (
    <div className="mx-auto flex h-full w-full max-w-3xl flex-col justify-center px-4 pb-[12dvh]">
      <h1 className="mb-6 text-center text-2xl font-semibold text-balance">
        What are you working on, {me.display_name}?
      </h1>
      <NewChat />
    </div>
  );
}

/** The message box that starts a conversation, inside a project or outside of any. */
export function NewChat({ project }: { project?: ProjectDetail }) {
  const can = useCan();
  const navigate = useNavigate();
  const [isTemporary, setTemporary] = useState(false);
  const options = useAnswerOptions(null, project);
  const ask = useAsk();
  const fromSources = !!project?.answer_from_sources && project.ready_documents > 0;
  const sources = useSourceChoice(fromSources ? EVERYTHING : null, "ask", project?.id);
  const agent = useAgentChoice(false);
  const mode = agent.isOn ? "agent" : sources.mode;
  const send = async (content: string) => {
    const { conversation } = await ask.mutateAsync({
      content,
      parent: null,
      isTemporary,
      project: project?.id,
      model: options.model?.id ?? null,
      reasoning_level: options.level,
      sources: sources.value,
      mode,
      ...(agent.isOn && { agent: agent.agent, skill: agent.skill?.id ?? null }),
    });
    const state: ChatLocationState = { level: options.level, sources: sources.value, mode, agent: agent.agent };
    navigate(`/c/${conversation.id}`, { state });
  };
  return (
    <>
      <Composer
        {...options}
        sources={sources}
        agent={agent}
        busy={ask.isPending}
        answering={false}
        temporary={project ? undefined : { value: isTemporary, onChange: setTemporary }}
        onModel={options.setModel}
        onLevel={options.setLevel}
        onSend={send}
        onStop={() => {}}
      />
      <div className="mt-3 space-y-2">
        {isTemporary && (
          <p className="text-muted text-center text-[13px]">
            A temporary chat stays out of your history, uses nothing from your memory and is erased after a day.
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
    </>
  );
}
