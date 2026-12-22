import { Bookmark, Sparkles } from "lucide-react";
import { type FormEvent, useState } from "react";

import { errorText } from "@/api/client";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { SidePanel } from "@/ui/SidePanel";
import { Notice, QueryState } from "@/ui/State";

import { useChangeArtifact, useVersions, type Version } from "./queries";

function describe(version: Version): string {
  if (version.reason === "restored") return `Version ${version.restored_from} restored`;
  if (version.by_ai) return "Written by an AI model";
  return { created: "Created", imported: "Imported from a file", edited: "Edited" }[version.reason];
}

interface Props {
  artifact: string;
  canEdit: boolean;
  open: number | null;
  /** Saves first, so that a name is given to what is on the screen. */
  flush: () => Promise<boolean>;
  onOpen: (version: number | null) => void;
  onClose: () => void;
}

export function VersionsPanel({ artifact, canEdit, open, flush, onOpen, onClose }: Props) {
  const [name, setName] = useState("");
  const query = useVersions(artifact);
  const keep = useChangeArtifact<Version>();
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    await flush();
    const path = `artifacts/${artifact}/versions`;
    keep.mutate({ path, method: "POST", body: { name: name.trim() } }, { onSuccess: () => setName("") });
  };
  return (
    <SidePanel
      title="Versions"
      onClose={onClose}
      top={
        canEdit && (
        <form onSubmit={submit} className="space-y-2 px-4 pb-3">
          <input
            aria-label="Name for this version"
            placeholder="Name this version"
            maxLength={100}
            className={inputClass}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Button type="submit" size="sm" className="w-full" busy={keep.isPending} disabled={!name.trim()}>
            <Bookmark className="size-4" aria-hidden />
            Keep this version
          </Button>
          {keep.isError && <Notice tone="danger">{errorText(keep.error)}</Notice>}
        </form>
      )
      }
    >
        <QueryState query={query}>
          {(versions) => (
            <ol className="-mx-2">
              {versions.map((version, index) => {
                const current = index === 0;
                const shown = current ? open === null : open === version.number;
                return (
                  <li key={version.number}>
                    <button
                      type="button"
                      aria-current={shown || undefined}
                      className={cn("hover:bg-hover w-full rounded-lg px-2.5 py-2 text-left", shown && "bg-hover")}
                      onClick={() => onOpen(current ? null : version.number)}
                    >
                      <span className="flex items-center gap-1.5 font-medium">
                        {version.name || (current ? "Now" : `Version ${version.number}`)}
                        {version.by_ai && <Sparkles className="text-accent size-3.5" aria-hidden />}
                      </span>
                      <span className="text-muted block text-[13px]">
                        {describe(version)}
                        {version.author_name && ` by ${version.author_name}`}
                      </span>
                      <span className="text-muted block text-[13px]">{formatDateTime(version.updated_at)}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
        </QueryState>
    </SidePanel>
  );
}
