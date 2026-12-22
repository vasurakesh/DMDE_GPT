import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { Confirm } from "@/ui/Dialog";
import { formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Empty, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { MemoryDialog } from "./MemoryDialog";
import { type Memory, type MemoryPlace, useChangeMemory, useMemories } from "./queries";

export const KINDS: Record<string, string> = { fact: "Fact", preference: "Preference", decision: "Decision" };

/** Everything that is remembered in one place, with a switch, an editor and a bin for each line. */
export function MemoryList({ place, canEdit }: { place: MemoryPlace; canEdit: boolean }) {
  const query = useMemories(place);
  const change = useChangeMemory();
  const toast = useToast();
  const allowed = useCan()("chat.use") && canEdit;
  const [editing, setEditing] = useState<Memory | "new" | null>(null);
  const [deleting, setDeleting] = useState<Memory | null>(null);
  const failed = { onError: (error: unknown) => toast(errorText(error), true) };
  return (
    <div className="space-y-3">
      {allowed && (
        <Button onClick={() => setEditing("new")}>
          <Plus className="size-4" aria-hidden />
          Add something to remember
        </Button>
      )}
      <QueryState query={query}>
        {(memories) =>
          memories.length === 0 ? (
            <div className="rounded-xl border border-dashed">
              <Empty title="Nothing is remembered yet" />
            </div>
          ) : (
            <ul aria-label="Memory" className="divide-y rounded-xl border">
              {memories.map((memory) => (
                <li key={memory.id} className="flex items-start gap-3 px-3 py-2.5">
                  <input
                    type="checkbox"
                    role="switch"
                    aria-label={`Use “${memory.text}”`}
                    title={memory.is_enabled ? "Answers use this" : "Answers do not use this"}
                    className="accent-accent mt-1 size-4 shrink-0"
                    disabled={!allowed}
                    checked={memory.is_enabled}
                    onChange={(e) =>
                      change.mutate(
                        { path: `memories/${memory.id}`, method: "PATCH", body: { is_enabled: e.target.checked } },
                        failed,
                      )
                    }
                  />
                  <div className="min-w-0 flex-1">
                    <p className={memory.is_enabled ? "wrap-anywhere" : "text-muted wrap-anywhere"}>{memory.text}</p>
                    <p className="text-muted text-[13px]">
                      {KINDS[memory.kind ?? "fact"]}
                      {!memory.is_enabled && ", turned off"}, {place.scope !== "user" && `${memory.created_by_name}, `}
                      {formatDateTime(memory.created_at)}
                      {memory.conversation && (
                        <>
                          {", "}
                          <Link to={`/c/${memory.conversation}`} className="underline">
                            from this chat
                          </Link>
                        </>
                      )}
                    </p>
                  </div>
                  {allowed && (
                    <div className="flex shrink-0">
                      <IconButton label="Edit" onClick={() => setEditing(memory)}>
                        <Pencil className="size-4" />
                      </IconButton>
                      <IconButton label="Delete" onClick={() => setDeleting(memory)}>
                        <Trash2 className="size-4" />
                      </IconButton>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
      {editing && (
        <MemoryDialog
          places={[{ place, label: "" }]}
          memory={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
      {deleting && (
        <Confirm
          title="Forget this?"
          text={`“${deleting.text}” is erased at once. Answers that were already written stay as they are.`}
          action="Forget"
          busy={change.isPending}
          onClose={() => setDeleting(null)}
          onConfirm={() =>
            change.mutate(
              { path: `memories/${deleting.id}`, method: "DELETE" },
              { ...failed, onSettled: () => setDeleting(null) },
            )
          }
        />
      )}
    </div>
  );
}
