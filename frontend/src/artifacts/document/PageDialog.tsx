import { type FormEvent, useState } from "react";

import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { InputField, SelectField } from "@/ui/Field";

import { PAGE_SIZES, type PageSetup } from "./model";

interface Props {
  page: PageSetup;
  onSave: (page: PageSetup) => void;
  onClose: () => void;
}

export function PageDialog({ page, onSave, onClose }: Props) {
  const [draft, setDraft] = useState(page);
  const set = (values: Partial<PageSetup>) => setDraft({ ...draft, ...values });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSave(draft);
    onClose();
  };
  return (
    <Dialog title="Page" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid grid-cols-3 gap-3">
          <SelectField label="Paper" value={draft.size} onChange={(e) => set({ size: e.target.value })}>
            {Object.keys(PAGE_SIZES).map((size) => (
              <option key={size}>{size}</option>
            ))}
          </SelectField>
          <SelectField
            label="Direction"
            value={draft.landscape ? "landscape" : "portrait"}
            onChange={(e) => set({ landscape: e.target.value === "landscape" })}
          >
            <option value="portrait">Portrait</option>
            <option value="landscape">Landscape</option>
          </SelectField>
          <InputField
            label="Margin (mm)"
            type="number"
            min={5}
            max={60}
            required
            value={draft.margin}
            onChange={(e) => set({ margin: Number(e.target.value) })}
          />
        </div>
        <InputField label="Header" maxLength={300} value={draft.header} onChange={(e) => set({ header: e.target.value })} />
        <InputField label="Footer" maxLength={300} value={draft.footer} onChange={(e) => set({ footer: e.target.value })} />
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={draft.numbers} onChange={(e) => set({ numbers: e.target.checked })} />
          Page numbers
        </label>
        <p className="text-muted text-[13px]">Word and PDF files repeat the header and the footer on every page.</p>
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary">
            Apply
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
