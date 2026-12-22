import { BookOpen, Sparkles } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";

import { SourceBar, SourceDialog } from "@/chat/SourceBar";
import { useAvailableModels } from "@/chat/queries";
import { useSourceChoice } from "@/chat/sources";
import { Button } from "@/ui/Button";
import { inputClass } from "@/ui/Field";
import { SidePanel } from "@/ui/SidePanel";
import { Notice } from "@/ui/State";

import { JobProgress } from "./JobProgress";
import { type Artifact, askForHelp, type Assistance, useJob } from "./queries";

export type Ask = Omit<Assistance, "sources" | "model">;
export type Result = Record<string, unknown>;

interface Props {
  artifact: Artifact;
  title?: string;
  /** What the free request is for. */
  label: string;
  placeholder: string;
  /** An empty request is enough. */
  optional?: boolean;
  withSources?: boolean;
  submit?: string;
  /** Turns the free request into work. A text says why it cannot. */
  onAsk: (instruction: string) => Ask | string;
  /** Ready-made requests and choices. They ask on their own. */
  children?: (ask: (build: () => Ask | string) => void, busy: boolean) => ReactNode;
  result: (result: Result, done: () => void) => ReactNode;
  onClose: () => void;
}

/** Asks the AI model for help with what is open. The person decides what happens with the answer. */
export function Assistant(props: Props) {
  const { artifact, title = "AI help", label, placeholder, optional, withSources = true, submit = "Ask", onAsk, onClose } = props;
  const [instruction, setInstruction] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [problem, setProblem] = useState("");
  const [choosing, setChoosing] = useState(false);
  const sources = useSourceChoice(null, "ask", artifact.project);
  const models = useAvailableModels();
  const work = useJob((job) => setResult(job.result));

  const ask = (build: () => Ask | string) => {
    const about = build();
    setProblem(typeof about === "string" ? about : "");
    if (typeof about === "string") return;
    setResult(null);
    void work.start(() => askForHelp(artifact.id, { ...about, sources: sources.value }));
  };
  const send = (event: FormEvent) => {
    event.preventDefault();
    ask(() => onAsk(instruction.trim()));
  };
  if (models.data?.length === 0) {
    return (
      <SidePanel title={title} onClose={onClose}>
        <p className="text-muted">No AI model has been set up yet.</p>
      </SidePanel>
    );
  }
  return (
    <SidePanel title={title} onClose={onClose}>
      <div className="space-y-4">
        {props.children?.(ask, work.busy)}
        <form onSubmit={send} className="space-y-2">
          <textarea
            aria-label={label}
            placeholder={placeholder}
            rows={3}
            maxLength={8000}
            className={inputClass}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          {withSources && sources.value && <SourceBar choice={{ ...sources, canCompare: false }} />}
          <div className="flex flex-wrap justify-between gap-2">
            {withSources && sources.allowed ? (
              <Button size="sm" variant="ghost" onClick={() => setChoosing(true)}>
                <BookOpen className="size-4" aria-hidden />
                {sources.value ? "Change the documents" : "Use documents"}
              </Button>
            ) : (
              <span />
            )}
            <Button
              type="submit"
              size="sm"
              variant="primary"
              disabled={work.busy || !sources.isReady || (!optional && !instruction.trim())}
            >
              <Sparkles className="size-4" aria-hidden />
              {submit}
            </Button>
          </div>
        </form>
        {problem && <Notice tone="warning">{problem}</Notice>}
        <JobProgress work={work} />
        {result && (
          <section aria-label="Answer" className="bg-raised space-y-3 rounded-lg border p-3">
            {props.result(result, () => setResult(null))}
          </section>
        )}
      </div>
      {choosing && <SourceDialog choice={sources} onClose={() => setChoosing(false)} />}
    </SidePanel>
  );
}

const CLASSIC = [
  ["rewrite", "Improve"],
  ["grammar", "Correct mistakes"],
  ["shorten", "Shorten"],
  ["expand", "Expand"],
  ["summarize", "Summarize"],
] as const;
const TONES = ["Formal", "Friendly", "Confident", "Neutral", "Simple", "Persuasive"];
const LANGUAGES = ["English", "German", "French", "Spanish", "Italian", "Portuguese", "Dutch", "Polish", "Hindi", "Telugu", "Tamil", "Arabic", "Chinese", "Japanese"];

interface TextProps {
  /** Those that only make sense in a longer text. */
  extra?: readonly (readonly [string, string])[];
  busy: boolean;
  onPick: (action: string, instruction: string) => void;
}

/** The usual work on a text. */
export function TextActions({ extra = [], busy, onPick }: TextProps) {
  const choice = (label: string, action: string, values: string[]) => (
    <select
      aria-label={label}
      className="bg-raised hover:bg-hover h-8 min-w-0 flex-1 rounded-lg border px-2 text-[13px]"
      disabled={busy}
      value=""
      onChange={(e) => onPick(action, e.target.value)}
    >
      <option value="">{label}</option>
      {values.map((value) => (
        <option key={value}>{value}</option>
      ))}
    </select>
  );
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1.5">
        {[...CLASSIC, ...extra].map(([action, name]) => (
          <Button key={action} size="sm" disabled={busy} onClick={() => onPick(action, "")}>
            {name}
          </Button>
        ))}
      </div>
      <div className="flex gap-1.5">
        {choice("Change the tone", "tone", TONES)}
        {choice("Translate", "translate", LANGUAGES)}
      </div>
    </div>
  );
}
