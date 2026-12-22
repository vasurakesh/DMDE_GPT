import { FileText, FolderOpen, GitCompareArrows, Library as LibraryIcon, LoaderCircle, TriangleAlert, X } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { useDocuments, useLibraries } from "@/knowledge/queries";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Dialog } from "@/ui/Dialog";
import { inputClass } from "@/ui/Field";
import { Empty, QueryState } from "@/ui/State";

import { type Chip, isEverything, type SourceChoice, type Sources, useSourceChips } from "./sources";

function ChipIcon({ chip }: { chip: Chip }) {
  if (chip.state === "busy") return <LoaderCircle className="text-accent size-3.5 shrink-0 animate-spin" aria-hidden />;
  if (chip.state === "failed") return <TriangleAlert className="text-danger size-3.5 shrink-0" aria-hidden />;
  const Icon = chip.kind === "library" ? FolderOpen : FileText;
  return <Icon className="text-accent size-3.5 shrink-0" aria-hidden />;
}

const CHIP = "bg-hover inline-flex max-w-full items-center gap-1.5 rounded-lg py-1 pr-1 pl-2 text-[13px]";

/** What the next question will be answered from, above the message box. */
export function SourceBar({ choice }: { choice: SourceChoice }) {
  const { value, chips, sending, error } = choice;
  if (!value && !sending && !error) return null;
  return (
    <div className="space-y-1.5 px-1 pt-1 pb-0.5">
      <ul aria-label="Sources" className="flex flex-wrap gap-1.5">
        {value && isEverything(value) && (
          <li className={CHIP}>
            <LibraryIcon className="text-accent size-3.5" aria-hidden />
            All documents
            <Remove name="All documents" onClick={() => choice.set(null)} />
          </li>
        )}
        {chips.map((chip) => (
          <li key={chip.id} className={CHIP}>
            <ChipIcon chip={chip} />
            <span className="truncate">{chip.name}</span>
            {chip.note && (
              <span className={cn("truncate", chip.state === "failed" ? "text-danger" : "text-muted")}>{chip.note}</span>
            )}
            <Remove name={chip.name} onClick={() => choice.remove(chip.id)} />
          </li>
        ))}
        {sending && (
          <li className={cn(CHIP, "pr-2")}>
            <LoaderCircle className="text-accent size-3.5 animate-spin" aria-hidden />
            <span className="truncate">{sending.name}</span>
            <span className="text-muted tabular-nums">{sending.percent}%</span>
          </li>
        )}
        {choice.canCompare && (
          <li>
            <button
              type="button"
              aria-pressed={choice.mode === "compare"}
              className={cn(
                "hover:bg-hover inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[13px]",
                choice.mode === "compare" && "bg-accent-soft border-accent",
              )}
              onClick={() => choice.setMode(choice.mode === "compare" ? "ask" : "compare")}
            >
              <GitCompareArrows className="size-3.5" aria-hidden />
              Compare these
            </button>
          </li>
        )}
      </ul>
      {error && (
        <p role="alert" className="text-danger px-1 text-[13px]">
          {error}
        </p>
      )}
    </div>
  );
}

function Remove({ name, onClick }: { name: string; onClick: () => void }) {
  return (
    <button type="button" aria-label={`Remove ${name}`} className="hover:bg-line shrink-0 rounded p-0.5" onClick={onClick}>
      <X className="size-3.5" aria-hidden />
    </button>
  );
}

/** The sources of a question that was already asked. */
export function AskedSources({ sources }: { sources: Sources }) {
  const chips = useSourceChips(sources);
  return (
    <p className="text-muted mt-1 max-w-[85%] text-right text-[13px]">
      From {isEverything(sources) ? "all documents" : chips.map((c) => c.name).join(", ")}
    </p>
  );
}

const ROW = "hover:bg-hover flex cursor-pointer items-center gap-2.5 px-3 py-2";

export function SourceDialog({ choice, onClose }: { choice: SourceChoice; onClose: () => void }) {
  const [draft, setDraft] = useState<Sources | null>(choice.value);
  const [some, setSome] = useState(!!choice.value && !isEverything(choice.value));
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const libraries = useLibraries();
  const documents = useDocuments({ search, ready: true });
  const chosen = draft ?? { libraries: [], documents: [] };
  const toggle = (kind: keyof Sources, id: string) =>
    setDraft({
      ...chosen,
      [kind]: chosen[kind].includes(id) ? chosen[kind].filter((x) => x !== id) : [...chosen[kind], id],
    });
  const count = chosen.libraries.length + chosen.documents.length;
  const options = [
    { label: "No documents", hint: "Answer from what the model knows", on: !some && !draft, pick: () => (setSome(false), setDraft(null)) },
    {
      label: "All documents",
      hint: "Search everything you can open",
      on: !some && !!draft,
      pick: () => (setSome(false), setDraft({ libraries: [], documents: [] })),
    },
    { label: "Chosen libraries and documents", hint: "", on: some, pick: () => setSome(true) },
  ];
  const matches = libraries.data?.filter((l) => l.name.toLowerCase().includes(search.toLowerCase())) ?? [];
  return (
    <Dialog title="Answer from" onClose={onClose}>
      <fieldset className="mb-3 space-y-1">
        <legend className="sr-only">Answer from</legend>
        {options.map((option) => (
          <label key={option.label} className="hover:bg-hover flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5">
            <input
              type="radio"
              name="scope"
              className="accent-accent size-4"
              checked={option.on}
              onChange={option.pick}
            />
            <span className="font-medium">{option.label}</span>
            <span className="text-muted text-[13px]">{option.hint}</span>
          </label>
        ))}
      </fieldset>
      {some && (
        <>
          <input
            type="search"
            aria-label="Find a library or document"
            placeholder="Find a library or document"
            className={`${inputClass} mb-2`}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <div className="max-h-72 overflow-y-auto rounded-lg border">
            <QueryState query={documents}>
              {(data) =>
                matches.length + data.results.length === 0 ? (
                  <Empty title="Nothing to choose">Add documents under Knowledge, or attach a file.</Empty>
                ) : (
                  <ul className="divide-y">
                    {matches.map((library) => (
                      <li key={library.id}>
                        <label className={ROW}>
                          <input
                            type="checkbox"
                            className="accent-accent size-4"
                            checked={chosen.libraries.includes(library.id)}
                            onChange={() => toggle("libraries", library.id)}
                          />
                          <FolderOpen className="text-accent size-4" aria-hidden />
                          <span className="min-w-0 flex-1 truncate">{library.name}</span>
                          <span className="text-muted text-[13px]">Whole library</span>
                        </label>
                      </li>
                    ))}
                    {data.results.map((document) => (
                      <li key={document.id}>
                        <label className={ROW}>
                          <input
                            type="checkbox"
                            className="accent-accent size-4"
                            checked={chosen.documents.includes(document.id)}
                            onChange={() => toggle("documents", document.id)}
                          />
                          <FileText className="text-muted size-4" aria-hidden />
                          <span className="min-w-0 flex-1 truncate">{document.title}</span>
                          <span className="text-muted max-w-32 truncate text-[13px]">{document.library_name}</span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )
              }
            </QueryState>
          </div>
          {documents.data?.next && <p className="text-muted mt-1.5 text-[13px]">There are more. Type a part of the title.</p>}
        </>
      )}
      <div className="mt-5 flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="primary"
          disabled={some && count === 0}
          onClick={() => {
            choice.set(draft);
            onClose();
          }}
        >
          {some && count > 0 ? `Use ${count} chosen` : "Use this"}
        </Button>
      </div>
    </Dialog>
  );
}
