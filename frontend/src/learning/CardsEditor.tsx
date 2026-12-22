import { GraduationCap, Plus, Redo2, Sparkles, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import type { EditorProps } from "@/artifacts/editor";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { IconButton } from "@/ui/IconButton";
import { Empty } from "@/ui/State";
import { Toolbar, ToolButton, ToolGap } from "@/ui/ToolButton";
import { useHistory, useUndoKeys } from "@/ui/useHistory";

import { MoreAssistant } from "./MoreAssistant";
import { type Card, newId } from "./queries";
import { SourceNote } from "./SourceNote";
import { Study } from "./Study";

interface CardsContent {
  cards: Card[];
}

const isWhole = (card: Card) => !!card.front.trim() && !!card.back.trim();

export default function CardsEditor({ artifact, content, canEdit, onChange }: EditorProps<CardsContent>) {
  // A card with an empty side stays on the screen, and is saved once both sides have words.
  const history = useHistory(content.cards, (cards) => onChange(() => ({ cards: cards.filter(isWhole) })));
  const cards = history.now;
  const [params, setParams] = useSearchParams();
  const [ai, setAi] = useState(false);
  const canUse = useCan()("artifacts.use");
  const studying = params.get("study") === "1";
  useUndoKeys(history, canEdit && !studying);
  const study = (on: boolean) => setParams(on ? { study: "1" } : {}, { replace: true });
  const set = (id: string, values: Partial<Card>) =>
    history.set((old) => old.map((card) => (card.id === id ? { ...card, ...values } : card)), `${id}-${Object.keys(values)[0]}`);
  const whole = cards.filter(isWhole);
  if (studying && whole.length) return <Study deck={artifact.id} cards={whole} onClose={() => study(false)} />;
  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <Toolbar label="Flashcards">
          {canEdit && (
            <>
              <ToolButton label="Undo" disabled={!history.canUndo} onClick={history.undo}>
                <Undo2 className="size-4" />
              </ToolButton>
              <ToolButton label="Redo" disabled={!history.canRedo} onClick={history.redo}>
                <Redo2 className="size-4" />
              </ToolButton>
              <ToolGap />
              <Button size="sm" variant="ghost" onClick={() => history.set([...cards, { id: newId(), front: "", back: "" }])}>
                <Plus className="size-4" aria-hidden />
                New card
              </Button>
            </>
          )}
          {canEdit && whole.length < cards.length && (
            <span role="note" className="text-warning ml-auto text-[13px]">
              {cards.length - whole.length} not saved yet. A card is saved once both sides have words.
            </span>
          )}
          <span className="text-muted ml-auto text-[13px]">{cards.length === 1 ? "1 card" : `${cards.length} cards`}</span>
          {canEdit && canUse && (
            <Button size="sm" variant={ai ? "secondary" : "ghost"} aria-pressed={ai} onClick={() => setAi(!ai)}>
              <Sparkles className="text-accent size-4" aria-hidden />
              More with AI
            </Button>
          )}
          <Button size="sm" variant="primary" disabled={!whole.length} onClick={() => study(true)}>
            <GraduationCap className="size-4" aria-hidden />
            Learn
          </Button>
        </Toolbar>
        <div className="bg-panel min-h-0 flex-1 overflow-y-auto p-4">
          {!cards.length && <Empty title="There are no cards yet">{canEdit && "Write the first one, or let the AI write some."}</Empty>}
          <ol className="mx-auto max-w-4xl space-y-3">
            {cards.map((card, index) => (
              <li key={card.id} className="bg-raised rounded-xl border p-3">
                <div className="flex items-start gap-3">
                  <span className="text-muted w-6 pt-2 text-right text-[13px] tabular-nums">{index + 1}</span>
                  <div className="grid min-w-0 flex-1 gap-3 md:grid-cols-2">
                    <Side label={`Question of card ${index + 1}`} hint="Question" value={card.front} readOnly={!canEdit} onChange={(front) => set(card.id, { front })} />
                    <Side label={`Answer of card ${index + 1}`} hint="Answer" value={card.back} readOnly={!canEdit} onChange={(back) => set(card.id, { back })} />
                    {card.source && (
                      <div className="md:col-span-2">
                        <SourceNote source={card.source} />
                      </div>
                    )}
                    {!isWhole(card) && <p className="text-muted text-[13px] md:col-span-2">A card is saved when both sides have words.</p>}
                  </div>
                  {canEdit && (
                    <IconButton label={`Delete card ${index + 1}`} onClick={() => history.set(cards.filter((one) => one.id !== card.id))}>
                      <Trash2 className="size-4" />
                    </IconButton>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      </div>
      {ai && canEdit && (
        <MoreAssistant<Card>
          artifact={artifact}
          field="cards"
          onAdd={(rows) => history.set((old) => [...old, ...rows])}
          onClose={() => setAi(false)}
          show={(card) => (
            <>
              <span className="block font-medium">{card.front}</span>
              <span className="text-muted block">{card.back}</span>
            </>
          )}
        />
      )}
    </div>
  );
}

interface SideProps {
  label: string;
  hint: string;
  value: string;
  readOnly: boolean;
  onChange: (value: string) => void;
}

const Side = ({ label, hint, value, readOnly, onChange }: SideProps) => (
  <textarea
    aria-label={label}
    placeholder={hint}
    rows={2}
    maxLength={4000}
    readOnly={readOnly}
    className="hover:bg-hover field-sizing-content min-h-15 w-full resize-none rounded-lg bg-transparent px-2 py-1.5"
    value={value}
    onChange={(e) => onChange(e.target.value)}
  />
);
