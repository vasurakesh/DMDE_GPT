import { Check, X } from "lucide-react";
import { useState } from "react";

import { errorText } from "@/api/client";
import { LEVELS } from "@/artifacts/kinds";
import { Markdown } from "@/chat/Markdown";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { SelectField } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Notice, QueryState } from "@/ui/State";

import { type Attempt, type Difficulty, drawQuestions, type Question, useAttempt, useAttempts } from "./queries";
import { SourceNote } from "./SourceNote";

interface Props {
  quiz: string;
  questions: Question[];
  onClose: () => void;
}

const percent = ({ right, total }: Pick<Attempt, "right" | "total">) => Math.round((right / total) * 100);

/** A quiz is also a bank of questions: each time takes as many as somebody wants, in a new order. */
export function TakeQuiz({ quiz, questions, onClose }: Props) {
  const [drawn, setDrawn] = useState<Question[] | null>(null);
  const [level, setLevel] = useState<Difficulty | "">("");
  const fitting = questions.filter((one) => !level || one.difficulty === level);
  const [count, setCount] = useState(10);
  const attempts = useAttempts(quiz);
  if (drawn) return <Running quiz={quiz} questions={drawn} onClose={onClose} onAgain={() => setDrawn(null)} />;
  const counts = [5, 10, 15, 20, 30].filter((n) => n < fitting.length);
  const most = Math.min(count, fitting.length);
  return (
    <div className="bg-panel h-full overflow-y-auto p-4">
      <div className="bg-raised mx-auto max-w-lg space-y-4 rounded-2xl border p-6">
        <h2 className="text-lg font-semibold">Take the quiz</h2>
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Difficulty" value={level} onChange={(e) => setLevel(e.target.value as Difficulty | "")}>
            {LEVELS.map(([id, name]) => (
              <option key={id} value={id}>
                {id ? name : "All"}
              </option>
            ))}
          </SelectField>
          <SelectField label="Questions" value={most} disabled={!fitting.length} onChange={(e) => setCount(Number(e.target.value))}>
            {[...counts, fitting.length].map((n) => (
              <option key={n} value={n}>
                {n === fitting.length ? `All ${n}` : n}
              </option>
            ))}
          </SelectField>
        </div>
        {!fitting.length && <p className="text-muted">There are no questions of this difficulty.</p>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Back</Button>
          <Button variant="primary" disabled={!fitting.length} onClick={() => setDrawn(drawQuestions(questions, level, most))}>
            Begin
          </Button>
        </div>
        <QueryState query={attempts}>
          {(list) =>
            list.length > 0 && (
              <section className="border-t pt-4">
                <h3 className="mb-2 font-medium">Your results</h3>
                <ul className="space-y-1.5">
                  {list.slice(0, 10).map((one) => (
                    <li key={one.id} className="flex items-center gap-3 text-[13px]">
                      <span className="text-muted w-36 shrink-0">{formatDateTime(one.created_at)}</span>
                      <span className="bg-line h-1.5 flex-1 overflow-hidden rounded-full">
                        <span className="bg-accent block h-full" style={{ width: `${percent(one)}%` }} />
                      </span>
                      <span className="tabular-nums">
                        {one.right} of {one.total}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )
          }
        </QueryState>
      </div>
    </div>
  );
}

interface RunningProps extends Props {
  onAgain: () => void;
}

function Running({ quiz, questions, onClose, onAgain }: RunningProps) {
  const [index, setIndex] = useState(0);
  const [choices, setChoices] = useState<Record<string, number>>({});
  const attempt = useAttempt(quiz);
  const question = questions[index];
  const send = (all: Record<string, number>) => attempt.mutate(questions.map(({ id }) => ({ question: id, choice: all[id] ?? null })));
  if (attempt.data) return <Results attempt={attempt.data} questions={questions} onClose={onClose} onAgain={onAgain} />;
  const chosen = question && choices[question.id];
  const isLast = index === questions.length - 1;
  return (
    <div className="bg-panel h-full overflow-y-auto p-4">
      <div className="mx-auto max-w-2xl">
        <div className="mb-3 flex items-center gap-3">
          <span className="text-muted text-[13px]">
            Question {index + 1} of {questions.length}
          </span>
          <Button size="sm" variant="ghost" className="ml-auto" onClick={onClose}>
            Stop
          </Button>
        </div>
        <fieldset className="bg-raised rounded-2xl border p-6">
          <legend className="sr-only">Question {index + 1}</legend>
          <div className="mb-4 text-base font-medium">
            <Markdown text={question!.text} />
          </div>
          <div className="space-y-2">
            {question!.options.map((option, n) => (
              <label key={n} className={cn("hover:bg-hover flex cursor-pointer items-start gap-3 rounded-lg border px-3 py-2.5", chosen === n && "border-accent bg-accent-soft")}>
                <input type="radio" name={question!.id} className="mt-1" checked={chosen === n} onChange={() => setChoices({ ...choices, [question!.id]: n })} />
                {option}
              </label>
            ))}
          </div>
        </fieldset>
        {attempt.isError && (
          <div className="mt-3">
            <Notice tone="danger">{errorText(attempt.error)}</Notice>
          </div>
        )}
        <div className="mt-3 flex justify-between">
          <Button disabled={index === 0} onClick={() => setIndex(index - 1)}>
            Back
          </Button>
          {isLast ? (
            <Button variant="primary" busy={attempt.isPending} onClick={() => send(choices)}>
              Finish
            </Button>
          ) : (
            <Button variant="primary" onClick={() => setIndex(index + 1)}>
              {chosen === undefined ? "Skip" : "Next"}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

function Results({ attempt, questions, onClose, onAgain }: { attempt: Attempt; questions: Question[]; onClose: () => void; onAgain: () => void }) {
  return (
    <div className="bg-panel h-full overflow-y-auto p-4">
      <div className="mx-auto max-w-2xl space-y-4">
        <div className="bg-raised rounded-2xl border p-6 text-center">
          <p role="status" className="text-3xl font-semibold tabular-nums">
            {attempt.right} of {attempt.total}
          </p>
          <p className="text-muted mt-1">{percent(attempt)}% right</p>
          <div className="mt-4 flex justify-center gap-2">
            <Button onClick={onClose}>Back to the questions</Button>
            <Button variant="primary" onClick={onAgain}>
              Take it again
            </Button>
          </div>
        </div>
        <ol className="space-y-3">
          {attempt.answers.map((graded) => {
            const question = questions.find((one) => one.id === graded.question)!;
            return (
              <li key={graded.question} className="bg-raised rounded-xl border p-4">
                <p className="flex items-start gap-2 font-medium">
                  {graded.is_right ? <Check className="text-accent mt-0.5 size-4 shrink-0" aria-label="Right" /> : <X className="text-danger mt-0.5 size-4 shrink-0" aria-label="Wrong" />}
                  {question.text}
                </p>
                <div className="mt-2 ml-6 space-y-2">
                  {!graded.is_right && (
                    <p className="text-muted">Your answer: {graded.choice === null ? "none" : question.options[graded.choice]}</p>
                  )}
                  <p>The right answer: {question.options[graded.answer]}</p>
                  {question.explanation && <p className="text-muted">{question.explanation}</p>}
                  <SourceNote source={question.source} />
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
