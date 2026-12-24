import { ArrowUp, BookOpen, ChevronDown, Clock, GraduationCap, Paperclip, Square } from "lucide-react";
import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";

import { AgentPicker, SkillBar, SkillCommandList, useSkillCommands } from "@/agents/AgentPicker";
import type { AgentChoice } from "@/agents/choice";
import { FileInput } from "@/knowledge/UploadArea";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { IconButton } from "@/ui/IconButton";
import { Menu, MenuChoices } from "@/ui/Menu";

import type { AvailableModel, ReasoningChoice } from "./queries";
import { SourceBar, SourceDialog } from "./SourceBar";
import type { SourceChoice } from "./sources";

export const REASONING_CHOICES: { value: ReasoningChoice; label: string; description: string }[] = [
  { value: "auto", label: "Auto", description: "Chosen from the wording of your message" },
  { value: "fast", label: "Fast", description: "Answers right away" },
  { value: "balanced", label: "Balanced", description: "Thinks briefly first" },
  { value: "deep", label: "Deep", description: "Thinks longer about hard problems" },
  { value: "maximum", label: "Maximum", description: "Takes the most time" },
];

interface Props {
  models: AvailableModel[];
  model: AvailableModel | undefined;
  level: ReasoningChoice;
  busy: boolean;
  answering: boolean;
  sources?: SourceChoice;
  agent?: AgentChoice;
  temporary?: { value: boolean; onChange: (value: boolean) => void };
  onModel: (id: string) => void;
  onLevel: (level: ReasoningChoice) => void;
  onSend: (text: string) => Promise<unknown>;
  onStop: () => void;
}

export function Composer(props: Props) {
  const { models, model, level, busy, answering, temporary, sources, agent } = props;
  const [text, setText] = useState("");
  const [choosing, setChoosing] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const files = useRef<HTMLInputElement>(null);
  const listId = useId();
  const commands = useSkillCommands(agent, text, () => setText(""));

  useEffect(() => {
    if (!area.current) return;
    area.current.style.height = "auto";
    area.current.style.height = `${area.current.scrollHeight}px`;
  }, [text]);

  const canSend = text.trim() !== "" && !!model && !busy && !answering && (sources?.isReady ?? true);
  const send = () => {
    if (!canSend) return;
    // A message that could not be sent stays in the box.
    props.onSend(text.trim()).then(
      () => setText(""),
      () => {},
    );
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (!event.nativeEvent.isComposing && !event.shiftKey && commands.onKey(event.key)) return event.preventDefault();
    // Enter also confirms a word in Japanese, Chinese and Korean input.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  };
  const picker = "h-8 gap-1.5 px-2.5 text-[13px]";
  return (
    <div className="bg-raised focus-within:border-accent rounded-2xl border p-2 shadow-sm">
      {sources && <SourceBar choice={sources} />}
      {agent?.allowed && <SkillBar choice={agent} text={text} />}
      <SkillCommandList commands={commands} id={listId} />
      <textarea
        ref={area}
        aria-label="Message"
        placeholder={agent?.canUseSkills ? "Ask anything, or type / for a skill" : "Ask anything"}
        aria-controls={commands.found.length > 0 ? listId : undefined}
        aria-activedescendant={commands.found.length > 0 ? `${listId}-${commands.at}` : undefined}
        autoFocus
        rows={1}
        className="placeholder:text-muted max-h-[40dvh] w-full resize-none bg-transparent px-2.5 py-2 text-[15px] leading-relaxed outline-none"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className="flex items-center gap-1">
        {sources?.canAttach && (
          <>
            <IconButton label="Attach files" onClick={() => files.current?.click()}>
              <Paperclip className="size-4" />
            </IconButton>
            <FileInput ref={files} label="Files to attach" multiple onFiles={sources.attach} />
          </>
        )}
        {sources?.allowed && (
          <Button variant="ghost" className={picker} onClick={() => setChoosing(true)}>
            <BookOpen className="size-4" aria-hidden />
            <span className="max-sm:sr-only">Sources</span>
          </Button>
        )}
        <Menu
          align="start"
          side="top"
          className="w-72"
          trigger={
            <Button variant="ghost" className={cn(picker, "min-w-0 shrink")}>
              <span className="truncate">{model?.display_name ?? "No model"}</span>
              <ChevronDown className="size-3.5 shrink-0" aria-hidden />
            </Button>
          }
        >
          <MenuChoices
            label="Model"
            value={model?.id ?? ""}
            onChange={props.onModel}
            choices={models.map((m) => ({
              value: m.id,
              label: m.display_name,
              description: m.is_available ? m.description : "Not running at the moment",
            }))}
          />
        </Menu>
        {model?.supports_reasoning && (
          <Menu
            align="start"
            side="top"
            className="w-72"
            trigger={
              <Button variant="ghost" className={picker}>
                {REASONING_CHOICES.find((c) => c.value === level)?.label}
                <span className="max-sm:hidden">reasoning</span>
                <ChevronDown className="size-3.5" aria-hidden />
              </Button>
            }
          >
            <MenuChoices
              label="Reasoning"
              value={level}
              choices={REASONING_CHOICES}
              onChange={(value) => props.onLevel(value as ReasoningChoice)}
            />
          </Menu>
        )}
        {agent?.allowed && <AgentPicker choice={agent} className={picker} />}
        {sources && (
          <Button
            variant="ghost"
            aria-pressed={sources.mode === "tutor" && !agent?.isOn}
            title="Explains step by step, and checks whether you understood"
            className={cn(picker, sources.mode === "tutor" && !agent?.isOn && "bg-accent-soft text-ink")}
            onClick={() => {
              sources.setMode(sources.mode === "tutor" && !agent?.isOn ? "ask" : "tutor");
              agent?.turnOff();
            }}
          >
            <GraduationCap className="size-4" aria-hidden />
            <span className="max-sm:sr-only">Tutor</span>
          </Button>
        )}
        {temporary && (
          <Button
            variant="ghost"
            aria-pressed={temporary.value}
            className={cn(picker, temporary.value && "bg-accent-soft text-ink")}
            onClick={() => temporary.onChange(!temporary.value)}
          >
            <Clock className="size-4" aria-hidden />
            <span className="max-sm:sr-only">Temporary</span>
          </Button>
        )}
        <div className="ml-auto">
          {answering ? (
            <IconButton label="Stop" variant="primary" onClick={props.onStop}>
              <Square className="size-3.5 fill-current" />
            </IconButton>
          ) : (
            <IconButton label="Send" variant="primary" disabled={!canSend} onClick={send}>
              <ArrowUp className="size-4.5" />
            </IconButton>
          )}
        </div>
      </div>
      {choosing && sources && <SourceDialog choice={sources} onClose={() => setChoosing(false)} />}
    </div>
  );
}
