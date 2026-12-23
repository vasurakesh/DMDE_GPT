import { useState } from "react";

import { errorText } from "@/api/client";
import { useProjects } from "@/projects/queries";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { SelectField } from "@/ui/Field";
import { Notice, QueryState } from "@/ui/State";

import { type Artifact, useChangeArtifact } from "./queries";

export function MoveToProject({ artifact, onMoved, onClose }: { artifact: Artifact; onMoved: () => void; onClose: () => void }) {
  const projects = useProjects("", 1, 100);
  const [chosen, setChosen] = useState(artifact.project ?? "");
  const change = useChangeArtifact();
  return (
    <Dialog title="Where it belongs" onClose={onClose}>
      {change.isError && <Notice tone="danger">{errorText(change.error)}</Notice>}
      <QueryState query={projects}>
        {(data) => (
          <SelectField
            label="Project"
            hint="Every member of a project can open what is in it. Its editors can change it."
            value={chosen}
            onChange={(e) => setChosen(e.target.value)}
          >
            <option value="">None, only for me</option>
            {data.results
              .filter((project) => project.level !== "view" || project.id === artifact.project)
              .map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
          </SelectField>
        )}
      </QueryState>
      <div className="mt-5 flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="primary"
          busy={change.isPending}
          disabled={chosen === (artifact.project ?? "")}
          onClick={() =>
            change.mutate(
              { path: `artifacts/${artifact.id}`, method: "PATCH", body: { project: chosen || null } },
              { onSuccess: onMoved },
            )
          }
        >
          Move
        </Button>
      </div>
    </Dialog>
  );
}
