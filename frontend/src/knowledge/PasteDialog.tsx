import { type FormEvent, useState } from "react";

import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { Field, inputClass, InputField } from "@/ui/Field";

/** A text file made in the browser, so that text becomes a source in the same way as a file. */
export function textFile(title: string, text: string): File {
  const name = title.replace(/[\\/:*?"<>|]+/g, " ").trim().slice(0, 120) || "Text";
  return new File([text], `${name}.md`, { type: "text/markdown" });
}

export function PasteDialog({ onFile, onClose }: { onFile: (file: File) => void; onClose: () => void }) {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onFile(textFile(title, text));
    onClose();
  };
  return (
    <Dialog title="Add text as a document" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <InputField
          label="Title"
          required
          autoFocus
          maxLength={120}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <Field label="Text">
          {(props) => (
            <textarea
              {...props}
              required
              rows={10}
              className={inputClass}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </Field>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!title.trim() || !text.trim()}>
            Add
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
