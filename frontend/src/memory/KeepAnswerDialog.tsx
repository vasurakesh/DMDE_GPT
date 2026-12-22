import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";

import { errorText } from "@/api/client";
import { useProject } from "@/projects/queries";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { InputField, SelectField } from "@/ui/Field";
import { Notice } from "@/ui/State";

import { useChangeNote } from "./queries";

interface Props {
  message: { id: string; content: string };
  suggestedTitle: string;
  project: string | null;
  onClose: () => void;
}

export function KeepAnswerDialog({ message, suggestedTitle, project, onClose }: Props) {
  const [title, setTitle] = useState(suggestedTitle);
  const [shared, setShared] = useState(false);
  const { data } = useProject(project);
  const canShare = !!data && data.level !== "view";
  const save = useChangeNote();
  const navigate = useNavigate();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { title, body: message.content, message: message.id, project: shared ? project : null };
    save.mutate({ path: "notes", method: "POST", body }, { onSuccess: (note) => navigate(`/notes/${note.id}`) });
  };
  return (
    <Dialog title="Keep this answer as a note" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
        <InputField
          label="Title"
          required
          autoFocus
          maxLength={200}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        {canShare && (
          <SelectField
            label="Where"
            value={shared ? "project" : "own"}
            onChange={(e) => setShared(e.target.value === "project")}
          >
            <option value="own">My notes, only for me</option>
            <option value="project">Notes of {data.name}, for every member</option>
          </SelectField>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending} disabled={!title.trim()}>
            Keep
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
