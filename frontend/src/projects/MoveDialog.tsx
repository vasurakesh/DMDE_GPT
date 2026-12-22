import { useDeferredValue, useState } from "react";

import { errorText } from "@/api/client";
import { type Conversation, useUpdateConversation } from "@/chat/queries";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { inputClass } from "@/ui/Field";
import { Empty, Notice, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { useProjects } from "./queries";

export function MoveDialog({ chat, onClose }: { chat: Conversation; onClose: () => void }) {
  const [text, setText] = useState("");
  const query = useProjects(useDeferredValue(text.trim()));
  const update = useUpdateConversation();
  const toast = useToast();
  return (
    <Dialog title="Move the chat to a project" onClose={onClose}>
      {update.isError && <Notice tone="danger">{errorText(update.error)}</Notice>}
      <p className="text-muted mb-3">
        Its next answers know the instructions, sources and memory of the project. The chat stays yours alone, and it
        cannot leave the project again.
      </p>
      <input
        type="search"
        aria-label="Find a project"
        placeholder="Find a project"
        className={`${inputClass} mb-3`}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <QueryState query={query}>
        {(data) =>
          data.results.length === 0 ? (
            <Empty title="No project to choose" />
          ) : (
            <ul aria-label="Projects" className="max-h-72 divide-y overflow-y-auto rounded-lg border">
              {data.results.map((project) => (
                <li key={project.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0 truncate">{project.name}</span>
                  <Button
                    size="sm"
                    busy={update.isPending}
                    onClick={() =>
                      update.mutate(
                        { id: chat.id, project: project.id },
                        {
                          onSuccess: () => {
                            toast(`Moved to ${project.name}.`);
                            onClose();
                          },
                        },
                      )
                    }
                  >
                    Move here
                  </Button>
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </Dialog>
  );
}
