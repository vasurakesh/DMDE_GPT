import { useEffect, useRef, useState } from "react";

import { errorText } from "@/api/client";
import { Markdown } from "@/chat/Markdown";
import { Button } from "@/ui/Button";
import { Notice, QueryState } from "@/ui/State";
import { isTyping } from "@/ui/useHistory";

import { type Card, type CardProgress, type Grade, queueOf, useDeckProgress, useReview } from "./queries";
import { SourceNote } from "./SourceNote";

const NEW_CARDS = 20;
const GRADES: [Grade, string, string][] = [
  ["again", "Not known", "1"],
  ["hard", "Hard", "2"],
  ["good", "Known", "3"],
  ["easy", "Easy", "4"],
];

interface Props {
  deck: string;
  cards: Card[];
  onClose: () => void;
}

export function Study(props: Props) {
  const query = useDeckProgress(props.deck);
  // An old answer from memory would show cards that were learned a moment ago.
  if (query.isFetching && !query.isFetchedAfterMount) return <QueryState query={{ ...query, data: undefined }}>{() => null}</QueryState>;
  return <QueryState query={query}>{(progress) => <Session {...props} progress={progress} />}</QueryState>;
}

function Session({ deck, cards, progress, onClose }: Props & { progress: CardProgress[] }) {
  const [queue, setQueue] = useState(() => queueOf(cards, progress, Date.now(), NEW_CARDS));
  const [total] = useState(queue.length);
  const [shown, setShown] = useState(false);
  const [done, setDone] = useState(0);
  const [last, setLast] = useState<CardProgress | null>(null);
  const review = useReview(deck);
  const box = useRef<HTMLDivElement>(null);
  const [card] = queue;

  const grade = (value: Grade) => {
    if (!card || !shown || review.isPending) return;
    review.mutate(
      { card: card.id, grade: value },
      {
        onSuccess: (now) => {
          setLast(now);
          setShown(false);
          // What was not known comes again at the end of this round.
          setQueue(([first, ...rest]) => (value === "again" ? [...rest, first!] : rest));
          if (value !== "again") setDone((old) => old + 1);
        },
      },
    );
  };
  const act = useRef(grade);
  act.current = grade;
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (isTyping(event.target) || event.ctrlKey || event.metaKey || event.altKey) return;
      const found = GRADES.find(([, , key]) => key === event.key);
      if (found) act.current(found[0]);
      else if (event.key === " ") {
        event.preventDefault();
        setShown(true);
      }
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, []);
  useEffect(() => box.current?.focus(), [card]);

  const all = () => setQueue(cards);
  if (!card) {
    return (
      <div className="bg-panel flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
        <p className="text-lg font-semibold">{total ? "Done for now" : "Nothing is due"}</p>
        <p className="text-muted">
          {total ? `You went through ${done} cards.` : "You know all of these cards for the moment."} The next ones come back when it is time to repeat them.
        </p>
        <div className="flex gap-2">
          <Button onClick={all}>Go through all cards again</Button>
          <Button variant="primary" onClick={onClose}>
            Back to the cards
          </Button>
        </div>
      </div>
    );
  }
  const share = Math.round((done / Math.max(1, done + queue.length)) * 100);
  return (
    <div className="bg-panel flex h-full flex-col p-4">
      <div className="mx-auto flex w-full max-w-2xl items-center gap-3">
        <div role="progressbar" aria-label="Progress" aria-valuenow={share} className="bg-line h-1.5 flex-1 overflow-hidden rounded-full">
          <div className="bg-accent h-full transition-[width]" style={{ width: `${share}%` }} />
        </div>
        <span className="text-muted text-[13px]">{queue.length} left</span>
        <Button size="sm" variant="ghost" onClick={onClose}>
          Stop
        </Button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-y-auto py-4">
        <div ref={box} tabIndex={-1} aria-label="Card" role="group" className="bg-raised w-full max-w-2xl rounded-2xl border p-8 text-center shadow-sm outline-none">
          <div className="text-lg font-medium">
            <Markdown text={card.front} />
          </div>
          {shown && (
            <div className="mt-6 space-y-4 border-t pt-6">
              <Markdown text={card.back} />
              <SourceNote source={card.source} />
            </div>
          )}
        </div>
      </div>
      <div className="mx-auto w-full max-w-2xl space-y-2">
        {review.isError && <Notice tone="danger">{errorText(review.error)}</Notice>}
        {shown ? (
          <div className="grid grid-cols-4 gap-2">
            {GRADES.map(([value, label, key]) => (
              <Button key={value} disabled={review.isPending} onClick={() => grade(value)}>
                {label}
                <kbd className="text-muted text-xs max-sm:hidden">{key}</kbd>
              </Button>
            ))}
          </div>
        ) : (
          <Button variant="primary" className="w-full" onClick={() => setShown(true)}>
            Show the answer
          </Button>
        )}
        <p role="status" className="text-muted h-5 text-center text-[13px]">
          {last && !shown && `The last card comes back ${when(last)}.`}
        </p>
      </div>
    </div>
  );
}

const words = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

function when({ due_at }: CardProgress): string {
  const minutes = (new Date(due_at).getTime() - Date.now()) / 60_000;
  if (minutes < 60) return words.format(Math.max(1, Math.round(minutes)), "minute");
  if (minutes < 60 * 20) return words.format(Math.round(minutes / 60), "hour");
  return words.format(Math.round(minutes / 60 / 24), "day");
}
