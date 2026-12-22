import { X } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { errorText, type Schema } from "@/api/client";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { Field, inputClass } from "@/ui/Field";
import { IconButton } from "@/ui/IconButton";
import { Notice, QueryState } from "@/ui/State";

import { type Grant, type Level, useAccess, useChangeKnowledge, usePrincipals } from "./queries";

export type LevelChoice = { value: Level; label: string };

const LEVELS: LevelChoice[] = [
  { value: "view", label: "Can read" },
  { value: "edit", label: "Can add and change" },
  { value: "manage", label: "Can also share and delete" },
];
const NAMES = { user: "Person", group: "Group", everyone: "Everyone with an account" };

const keyOf = (grant: Grant) => grant.user ?? grant.group ?? "everyone";

interface GrantsProps {
  grants: Grant[];
  levels: LevelChoice[];
  onChange: (grants: Grant[]) => void;
}

export function Grants({ grants, levels, onChange }: GrantsProps) {
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const found = usePrincipals(search);
  const add = (grant: Grant) => {
    if (!grants.some((g) => keyOf(g) === keyOf(grant))) onChange([...grants, grant]);
    setText("");
  };
  const toGrant = (p: Schema["Principal"]): Grant => ({
    principal: p.principal,
    user: p.principal === "user" ? p.id : null,
    group: p.principal === "group" ? p.id : null,
    level: "view",
    name: p.name,
  });
  const results = found.data?.filter((p) => !grants.some((g) => keyOf(g) === p.id)) ?? [];
  return (
    <div className="space-y-3">
      <Field label="Add people or groups">
        {(props) => (
          <input
            {...props}
            type="search"
            autoComplete="off"
            placeholder="Type a name"
            className={inputClass}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        )}
      </Field>
      {search && found.data && (
        <ul aria-label="Matches" className="max-h-48 divide-y overflow-y-auto rounded-lg border">
          {results.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                className="hover:bg-hover flex w-full items-baseline gap-2 px-3 py-2 text-left"
                onClick={() => add(toGrant(p))}
              >
                {p.name}
                <span className="text-muted text-[13px]">{p.principal === "group" ? "Group" : p.detail}</span>
              </button>
            </li>
          ))}
          {results.length === 0 && <li className="text-muted px-3 py-2">Nobody else has this name.</li>}
        </ul>
      )}
      <ul aria-label="Who has access" className="divide-y">
        {grants.map((grant) => (
          <li key={keyOf(grant)} className="flex items-center gap-2 py-2">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{grant.name}</p>
              <p className="text-muted text-[13px]">{NAMES[grant.principal]}</p>
            </div>
            <select
              aria-label={`Rights of ${grant.name}`}
              className={`${inputClass} w-auto`}
              value={grant.level}
              onChange={(e) =>
                onChange(grants.map((g) => (g === grant ? { ...g, level: e.target.value as Level } : g)))
              }
            >
              {levels.map((level) => (
                <option key={level.value} value={level.value}>
                  {level.label}
                </option>
              ))}
            </select>
            <IconButton label={`Remove ${grant.name}`} onClick={() => onChange(grants.filter((g) => g !== grant))}>
              <X className="size-4" />
            </IconButton>
          </li>
        ))}
      </ul>
      {!grants.some((g) => g.principal === "everyone") && (
        <Button
          size="sm"
          onClick={() => add({ principal: "everyone", user: null, group: null, level: "view", name: "Everyone" })}
        >
          Add everyone
        </Button>
      )}
    </div>
  );
}

function Footer({ busy, onClose, onSave }: { busy: boolean; onClose: () => void; onSave: () => void }) {
  return (
    <div className="mt-5 flex justify-end gap-2">
      <Button onClick={onClose}>Cancel</Button>
      <Button variant="primary" busy={busy} onClick={onSave}>
        Save
      </Button>
    </div>
  );
}

export function LibraryAccessDialog({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const path = `libraries/${id}/access`;
  const query = useAccess<Schema["Access"]>(path);
  const save = useChangeKnowledge();
  const [draft, setDraft] = useState<Grant[] | null>(null);
  return (
    <Dialog title={`Share ${name}`} onClose={onClose}>
      <QueryState query={query}>
        {(data) => (
          <>
            {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
            <p className="text-muted mb-4">
              {data.owner_name} owns this library. Others see it only if you add them here.
            </p>
            <Grants grants={draft ?? data.grants} levels={LEVELS} onChange={setDraft} />
            <Footer
              busy={save.isPending}
              onClose={onClose}
              onSave={() =>
                save.mutate({ path, method: "PUT", body: { grants: draft ?? data.grants } }, { onSuccess: onClose })
              }
            />
          </>
        )}
      </QueryState>
    </Dialog>
  );
}

export function DocumentAccessDialog({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const path = `documents/${id}/access`;
  const query = useAccess<Schema["DocumentAccess"]>(path);
  const save = useChangeKnowledge();
  const [draft, setDraft] = useState<Schema["DocumentAccess"] | null>(null);
  return (
    <Dialog title={`Access to ${name}`} onClose={onClose}>
      <QueryState query={query}>
        {(data) => {
          const value = draft ?? data;
          return (
            <>
              {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
              <fieldset className="mb-4 space-y-2">
                <legend className="sr-only">Who can open this document</legend>
                <label className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="restricted"
                    className="accent-accent size-4"
                    checked={!value.is_restricted}
                    onChange={() => setDraft({ ...value, is_restricted: false })}
                  />
                  Everyone who can open the library
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="restricted"
                    className="accent-accent size-4"
                    checked={value.is_restricted}
                    onChange={() => setDraft({ ...value, is_restricted: true })}
                  />
                  Only the library's managers and the people named here
                </label>
              </fieldset>
              {value.is_restricted && (
                <Grants
                  grants={value.grants}
                  levels={LEVELS.slice(0, 2)}
                  onChange={(grants) => setDraft({ ...value, grants })}
                />
              )}
              <Footer
                busy={save.isPending}
                onClose={onClose}
                onSave={() => save.mutate({ path, method: "PUT", body: value }, { onSuccess: onClose })}
              />
            </>
          );
        }}
      </QueryState>
    </Dialog>
  );
}
