import { CircleDot, ListChecks, Plus, Redo2, Sparkles, Trash2, Undo2, X } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import type { EditorProps } from "@/artifacts/editor";
import { LEVELS } from "@/artifacts/kinds";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { IconButton } from "@/ui/IconButton";
import { Empty } from "@/ui/State";
import { Toolbar, ToolButton, ToolGap } from "@/ui/ToolButton";
import { useHistory, useUndoKeys } from "@/ui/useHistory";

import { MoreAssistant } from "./MoreAssistant";
import { type Difficulty, newId, type Question } from "./queries";
import { SourceNote } from "./SourceNote";
import { TakeQuiz } from "./TakeQuiz";

interface QuizContent {
  questions: Question[];
}

const isWhole = (question: Question) => !!question.text.trim() && question.options.length > 1 && question.options.every((one) => one.trim());

export default function QuizEditor({ artifact, content, canEdit, onChange }: EditorProps<QuizContent>) {
  const history = useHistory(content.questions, (questions) => onChange(() => ({ questions: questions.filter(isWhole) })));
  const questions = history.now;
  const [params, setParams] = useSearchParams();
  const [ai, setAi] = useState(false);
  const canUse = useCan()("artifacts.use");
  const taking = params.get("take") === "1";
  useUndoKeys(history, canEdit && !taking);
  const take = (on: boolean) => setParams(on ? { take: "1" } : {}, { replace: true });
  const set = (id: string, values: Partial<Question>, merge = "") =>
    history.set((old) => old.map((one) => (one.id === id ? { ...one, ...values } : one)), merge && `${id}-${merge}`);
  const whole = questions.filter(isWhole);
  if (taking && whole.length) return <TakeQuiz quiz={artifact.id} questions={whole} onClose={() => take(false)} />;
  const add = () => history.set([...questions, { id: newId(), text: "", options: ["", "", "", ""], answer: 0, explanation: "", difficulty: "medium" }]);
  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <Toolbar label="Quiz">
          {canEdit && (
            <>
              <ToolButton label="Undo" disabled={!history.canUndo} onClick={history.undo}>
                <Undo2 className="size-4" />
              </ToolButton>
              <ToolButton label="Redo" disabled={!history.canRedo} onClick={history.redo}>
                <Redo2 className="size-4" />
              </ToolButton>
              <ToolGap />
              <Button size="sm" variant="ghost" onClick={add}>
                <Plus className="size-4" aria-hidden />
                New question
              </Button>
            </>
          )}
          {canEdit && whole.length < questions.length && (
            <span role="note" className="text-warning ml-auto text-[13px]">
              {questions.length - whole.length} not saved yet. A question is saved once it and all of its answers have words.
            </span>
          )}
          <span className="text-muted ml-auto text-[13px]">{questions.length === 1 ? "1 question" : `${questions.length} questions`}</span>
          {canEdit && canUse && (
            <Button size="sm" variant={ai ? "secondary" : "ghost"} aria-pressed={ai} onClick={() => setAi(!ai)}>
              <Sparkles className="text-accent size-4" aria-hidden />
              More with AI
            </Button>
          )}
          <Button size="sm" variant="primary" disabled={!whole.length} onClick={() => take(true)}>
            <ListChecks className="size-4" aria-hidden />
            Take the quiz
          </Button>
        </Toolbar>
        <div className="bg-panel min-h-0 flex-1 overflow-y-auto p-4">
          {!questions.length && <Empty title="There are no questions yet">{canEdit && "Write the first one, or let the AI write some."}</Empty>}
          <ol className="mx-auto max-w-3xl space-y-3">
            {questions.map((question, index) => (
              <Edited
                key={question.id}
                question={question}
                number={index + 1}
                canEdit={canEdit}
                onChange={(values, merge) => set(question.id, values, merge)}
                onRemove={() => history.set(questions.filter((one) => one.id !== question.id))}
              />
            ))}
          </ol>
        </div>
      </div>
      {ai && canEdit && (
        <MoreAssistant<Question>
          artifact={artifact}
          field="questions"
          onAdd={(rows) => history.set((old) => [...old, ...rows])}
          onClose={() => setAi(false)}
          show={(question) => (
            <>
              <span className="block font-medium">{question.text}</span>
              {question.options.map((option, index) => (
                <span key={index} className={cn("text-muted block", index === question.answer && "text-accent")}>
                  {option}
                  {index === question.answer && " (right)"}
                </span>
              ))}
            </>
          )}
        />
      )}
    </div>
  );
}

interface EditedProps {
  question: Question;
  number: number;
  canEdit: boolean;
  onChange: (values: Partial<Question>, merge?: string) => void;
  onRemove: () => void;
}

const field = "hover:bg-hover field-sizing-content w-full resize-none rounded-lg bg-transparent px-2 py-1.5";

function Edited({ question, number, canEdit, onChange, onRemove }: EditedProps) {
  const { options, answer } = question;
  const removeOption = (index: number) =>
    onChange({ options: options.toSpliced(index, 1), answer: index === answer ? 0 : index < answer ? answer - 1 : answer });
  return (
    <li className="bg-raised rounded-xl border p-3">
      <div className="flex items-start gap-2">
        <span className="text-muted w-6 pt-2 text-right text-[13px] tabular-nums">{number}</span>
        <textarea
          aria-label={`Question ${number}`}
          placeholder="Question"
          rows={1}
          maxLength={4000}
          readOnly={!canEdit}
          className={cn(field, "font-medium")}
          value={question.text}
          onChange={(e) => onChange({ text: e.target.value }, "text")}
        />
        <select
          aria-label={`Difficulty of question ${number}`}
          disabled={!canEdit}
          className="bg-raised h-8 rounded-lg border px-1.5 text-[13px]"
          value={question.difficulty}
          onChange={(e) => onChange({ difficulty: e.target.value as Difficulty })}
        >
          {LEVELS.slice(1).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
        {canEdit && (
          <IconButton label={`Delete question ${number}`} onClick={onRemove}>
            <Trash2 className="size-4" />
          </IconButton>
        )}
      </div>
      <ul className="mt-1 ml-8 space-y-0.5">
        {options.map((option, index) => (
          <li key={index} className="flex items-center gap-1">
            <button
              type="button"
              role="radio"
              aria-checked={index === answer}
              aria-label={`Answer ${index + 1} is right`}
              title="The right answer"
              disabled={!canEdit}
              className={cn("grid size-7 shrink-0 place-items-center rounded-full", index === answer ? "text-accent" : "text-line hover:text-muted")}
              onClick={() => onChange({ answer: index })}
            >
              <CircleDot className="size-4" />
            </button>
            <input
              aria-label={`Question ${number}, answer ${index + 1}`}
              placeholder={`Answer ${index + 1}`}
              maxLength={1000}
              readOnly={!canEdit}
              className={cn(field, index === answer && "text-accent")}
              value={option}
              onChange={(e) => onChange({ options: options.with(index, e.target.value) }, `option-${index}`)}
            />
            {canEdit && options.length > 2 && (
              <IconButton label={`Remove answer ${index + 1}`} onClick={() => removeOption(index)}>
                <X className="size-4" />
              </IconButton>
            )}
          </li>
        ))}
      </ul>
      <div className="ml-8 space-y-2">
        {canEdit && options.length < 8 && (
          <Button size="sm" variant="ghost" onClick={() => onChange({ options: [...options, ""] })}>
            <Plus className="size-3.5" aria-hidden />
            Another answer
          </Button>
        )}
        <textarea
          aria-label={`Explanation of question ${number}`}
          placeholder="Explanation, shown after the answer"
          rows={1}
          maxLength={4000}
          readOnly={!canEdit}
          className={cn(field, "text-muted")}
          value={question.explanation}
          onChange={(e) => onChange({ explanation: e.target.value }, "explanation")}
        />
        <SourceNote source={question.source} />
        {!isWhole(question) && <p className="text-muted text-[13px]">A question is saved when it and all of its answers have words.</p>}
      </div>
    </li>
  );
}
