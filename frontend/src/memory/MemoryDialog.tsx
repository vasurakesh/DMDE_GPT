import { type FormEvent, useState } from "react";

import { errorText } from "@/api/client";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { Field, inputClass, SelectField } from "@/ui/Field";
import { Notice } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { type Memory, type MemoryKind, type MemoryPlace, useChangeMemory } from "./queries";

const MAX_LENGTH = 1000;

interface Props {
  /** Where it can be remembered. The first one is chosen. */
  places: { place: MemoryPlace; label: string }[];
  memory?: Memory;
  /** The message that it comes from, and its text to start with. */
  message?: { id: string; text: string };
  onClose: () => void;
}

export function MemoryDialog({ places, memory, message, onClose }: Props) {
  const [text, setText] = useState(memory?.text ?? message?.text.slice(0, MAX_LENGTH) ?? "");
  const [kind, setKind] = useState<MemoryKind>(memory?.kind ?? "fact");
  const [chosen, setChosen] = useState(0);
  const save = useChangeMemory();
  const toast = useToast();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      memory
        ? { path: `memories/${memory.id}`, method: "PATCH", body: { text, kind } }
        : { path: "memories", method: "POST", body: { ...places[chosen]?.place, text, kind, message: message?.id } },
      {
        onSuccess: () => {
          toast("Later answers will know this.");
          onClose();
        },
      },
    );
  };
  return (
    <Dialog title={memory ? "Edit what is remembered" : "Remember something"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <Field label="What to remember" hint="Short, and clear without the conversation.">
          {(props) => (
            <textarea
              {...props}
              required
              autoFocus
              rows={4}
              maxLength={MAX_LENGTH}
              className={inputClass}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </Field>
        <SelectField label="Kind" value={kind} onChange={(e) => setKind(e.target.value as MemoryKind)}>
          <option value="fact">Fact</option>
          <option value="preference">Preference: how answers should be</option>
          <option value="decision">Decision that was made</option>
        </SelectField>
        {places.length > 1 && (
          <SelectField label="For" value={chosen} onChange={(e) => setChosen(Number(e.target.value))}>
            {places.map(({ label }, index) => (
              <option key={label} value={index}>
                {label}
              </option>
            ))}
          </SelectField>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending} disabled={!text.trim()}>
            {memory ? "Save" : "Remember"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
