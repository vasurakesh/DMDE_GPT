import { Brain } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useCan } from "@/auth/session";
import { MemoryDialog } from "@/memory/MemoryDialog";
import type { MemoryPlace } from "@/memory/queries";
import { useProject } from "@/projects/queries";
import { Dialog } from "@/ui/Dialog";

import type { Message } from "./tree";

const SCOPES = { user: "About you", project: "From the project", organization: "For everyone" };

/** What an answer was told besides the conversation, so that nobody has to guess. */
export function Known({ message, project }: { message: Message; project: string | null }) {
  const [open, setOpen] = useState(false);
  const { memories, instructions_version: version } = message;
  if (!memories.length && version === null) return null;
  const count = memories.length === 1 ? "1 memory" : `${memories.length} memories`;
  const parts = [version !== null && "project instructions", memories.length > 0 && count].filter(Boolean);
  return (
    <>
      <button
        type="button"
        className="text-muted hover:text-ink ml-2 inline-flex items-center gap-1.5 text-[13px] underline-offset-2 hover:underline"
        onClick={() => setOpen(true)}
      >
        <Brain className="size-3.5" aria-hidden />
        Used {parts.join(" and ")}
      </button>
      {open && (
        <Dialog title="What this answer was told" onClose={() => setOpen(false)}>
          <div className="space-y-4">
            {version !== null && (
              <p>
                Version {version} of the{" "}
                <Link to={`/projects/${project}/settings`} className="text-accent underline">
                  instructions of the project
                </Link>
                .
              </p>
            )}
            {memories.length > 0 && (
              <ul className="divide-y rounded-lg border">
                {memories.map((memory) => (
                  <li key={memory.id} className="px-3 py-2">
                    <p className="wrap-anywhere">{memory.text}</p>
                    <p className="text-muted text-[13px]">{SCOPES[memory.scope]}</p>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-muted text-[13px]">
              You change or delete your own memory under{" "}
              <Link to="/settings" className="underline">
                Settings
              </Link>
              {project && (
                <>
                  , and that of the project under{" "}
                  <Link to={`/projects/${project}/memory`} className="underline">
                    Memory
                  </Link>
                </>
              )}
              .
            </p>
          </div>
        </Dialog>
      )}
    </>
  );
}

interface RememberProps {
  message: { id: string; content: string };
  project: string | null;
  onClose: () => void;
}

/** Keeps something from a message for the person, or for the project if they may add to it. */
export function Remember({ message, project, onClose }: RememberProps) {
  const { data, isLoading } = useProject(project);
  const can = useCan();
  if (isLoading) return null;
  const places: { place: MemoryPlace; label: string }[] = [{ place: { scope: "user" }, label: "Only me, in every chat" }];
  if (data && data.level !== "view") {
    places.unshift({ place: { scope: "project", project: data.id }, label: `Everyone in ${data.name}` });
  }
  if (can("memory.admin")) places.push({ place: { scope: "organization" }, label: "Everyone in the organization" });
  return <MemoryDialog places={places} message={{ id: message.id, text: message.content }} onClose={onClose} />;
}
