import { Flame, GalleryVerticalEnd, GraduationCap, ListChecks, NotebookPen, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { CreateDialog } from "@/artifacts/CreateDialog";
import { LEARNING_KINDS } from "@/artifacts/kinds";
import type { Kind } from "@/artifacts/queries";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { formatDateTime } from "@/ui/format";
import { Stat } from "@/ui/Stat";
import { Empty, QueryState } from "@/ui/State";

import { type Overview, useOverview } from "./queries";

const day = new Intl.DateTimeFormat(undefined, { weekday: "short" });
const date = new Intl.DateTimeFormat(undefined, { weekday: "long", day: "numeric", month: "long" });

export function LearningPage() {
  const query = useOverview();
  const canUse = useCan()("artifacts.use");
  const [creating, setCreating] = useState<Kind | null>(null);
  return (
    <div className="mx-auto max-w-4xl px-4 py-6">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="mr-auto basis-72 grow">
          <h1 className="text-xl font-semibold">Learning</h1>
          <p className="text-muted">Flashcards and quizzes from your documents. Only you see your progress.</p>
        </div>
        {canUse && (
          <>
            <Link to="/" state={{ mode: "tutor" }} className="hover:bg-hover inline-flex h-9 items-center gap-2 rounded-lg border px-3.5 font-medium">
              <GraduationCap className="size-4" aria-hidden />
              Ask the tutor
            </Link>
            <Button onClick={() => setCreating("document")}>
              <NotebookPen className="size-4" aria-hidden />
              Study guide
            </Button>
            <Button variant="primary" onClick={() => setCreating("cards")}>
              <Plus className="size-4" aria-hidden />
              New
            </Button>
          </>
        )}
      </div>
      <QueryState query={query}>{(overview) => <Shown overview={overview} />}</QueryState>
      {creating && (
        <CreateDialog
          kinds={creating === "document" ? ["document"] : LEARNING_KINDS}
          first={creating}
          options={creating === "document" ? { style: "study_guide" } : undefined}
          onClose={() => setCreating(null)}
        />
      )}
    </div>
  );
}

function Shown({ overview }: { overview: Overview }) {
  const { decks, quizzes, schedule } = overview;
  if (!decks.length && !quizzes.length) {
    return (
      <div className="rounded-xl border border-dashed">
        <Empty title="Nothing to learn yet">Create flashcards or a quiz from your documents, or from a topic.</Empty>
      </div>
    );
  }
  const most = Math.max(1, ...schedule.map((one) => one.cards));
  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Due now" value={String(overview.due)} note={overview.due === 1 ? "card to repeat" : "cards to repeat"} />
        <Stat label="Today" value={String(overview.done_today)} note="cards and quizzes done" />
        <Stat label="Days in a row" value={String(overview.streak)} note={overview.streak ? "Keep going" : "Begin today"} />
      </div>
      {schedule.some((one) => one.cards > 0) && (
        <section aria-labelledby="schedule" className="rounded-xl border p-4">
          <h2 id="schedule" className="mb-3 flex items-center gap-2 font-semibold">
            <Flame className="text-accent size-4" aria-hidden />
            Repetitions in the next two weeks
          </h2>
          <ol className="flex h-32 items-end gap-1.5">
            {schedule.map((one) => {
              const at = new Date(`${one.date}T12:00`);
              return (
                <li key={one.date} title={`${date.format(at)}: ${one.cards} cards`} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
                  <span className="text-muted text-xs tabular-nums">{one.cards || ""}</span>
                  <span aria-hidden className="bg-accent w-full max-w-10 rounded-t" style={{ height: `${(one.cards / most) * 70}%`, minHeight: one.cards ? 3 : 0 }} />
                  <span className="text-muted text-xs">
                    <span className="sr-only">{date.format(at)}</span>
                    <span aria-hidden className="max-sm:hidden">
                      {day.format(at)}
                    </span>
                    <span aria-hidden className="sm:hidden">
                      {day.format(at).slice(0, 1)}
                    </span>
                  </span>
                </li>
              );
            })}
          </ol>
        </section>
      )}
      {decks.length > 0 && (
        <section aria-labelledby="decks">
          <h2 id="decks" className="mb-2 font-semibold">
            Flashcards
          </h2>
          <ul className="divide-y rounded-xl border">
            {decks.map((deck) => (
              <li key={deck.id} className="flex flex-wrap items-center gap-3 px-3 py-3">
                <GalleryVerticalEnd className="text-accent size-4.5 shrink-0" aria-hidden />
                <Link to={`/artifacts/${deck.id}`} className="min-w-40 flex-1 hover:underline">
                  <span className="block truncate font-medium">{deck.title}</span>
                  <span className="text-muted block text-[13px]">
                    {deck.cards} cards, {deck.known} known well{deck.project_name && `, in ${deck.project_name}`}
                  </span>
                </Link>
                <span className="text-muted text-[13px]">
                  {deck.due} due, {deck.new} new
                </span>
                {deck.cards > 0 && (
                  <Link to={`/artifacts/${deck.id}?study=1`} className="bg-raised hover:bg-hover inline-flex h-8 items-center rounded-lg border px-2.5 text-[13px] font-medium">
                    Learn
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {quizzes.length > 0 && (
        <section aria-labelledby="quizzes">
          <h2 id="quizzes" className="mb-2 font-semibold">
            Quizzes
          </h2>
          <ul className="divide-y rounded-xl border">
            {quizzes.map((quiz) => (
              <li key={quiz.id} className="flex flex-wrap items-center gap-3 px-3 py-3">
                <ListChecks className="text-accent size-4.5 shrink-0" aria-hidden />
                <Link to={`/artifacts/${quiz.id}`} className="min-w-40 flex-1 hover:underline">
                  <span className="block truncate font-medium">{quiz.title}</span>
                  <span className="text-muted block text-[13px]">
                    {quiz.questions} questions{quiz.project_name && `, in ${quiz.project_name}`}
                  </span>
                </Link>
                <span className="text-muted text-[13px]">
                  {quiz.attempts ? `Best result ${quiz.best_percent}%, last on ${formatDateTime(quiz.last_at)}` : "Not taken yet"}
                </span>
                {quiz.questions > 0 && (
                  <Link to={`/artifacts/${quiz.id}?take=1`} className="bg-raised hover:bg-hover inline-flex h-8 items-center rounded-lg border px-2.5 text-[13px] font-medium">
                    Take it
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
