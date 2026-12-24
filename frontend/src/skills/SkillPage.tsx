import { useQuery } from "@tanstack/react-query";
import { Download, MessageSquare, Pencil, Share2, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import type { AgentState } from "@/agents/choice";
import { api, errorText, type Schema } from "@/api/client";
import { useCan } from "@/auth/session";
import { Grants, type LevelChoice } from "@/knowledge/AccessDialog";
import type { Grant } from "@/knowledge/queries";
import { useProjects } from "@/projects/queries";
import { Button } from "@/ui/Button";
import { Confirm, Dialog } from "@/ui/Dialog";
import { formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { Notice, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { CATEGORIES, type Skill, useChangeSkill, useSkill } from "./queries";
import { skillNote } from "./SkillsPage";
import { VersionView } from "./VersionView";

export function SkillPage() {
  const { id = "" } = useParams();
  return <QueryState query={useSkill(id)}>{(skill) => <Shown key={id} skill={skill} />}</QueryState>;
}

const VERSION_STATES = { draft: "Draft", pending: "Waits for a review", approved: "Approved", rejected: "Not approved" };

function Shown({ skill }: { skill: Skill }) {
  const can = useCan();
  const navigate = useNavigate();
  const toast = useToast();
  const change = useChangeSkill<unknown>();
  const [dialog, setDialog] = useState<"share" | "remove" | null>(null);
  const { version } = skill;
  const canChange = skill.is_mine && can("skills.create");
  const use = () => {
    const state: AgentState = { skill };
    navigate("/", { state });
  };
  const submit = () =>
    change.mutate(
      { path: `skills/${skill.id}/submit`, method: "POST" },
      { onSuccess: () => toast("A reviewer will look at it."), onError: (error) => toast(errorText(error), true) },
    );
  return (
    <div className="space-y-6">
      <header>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-semibold wrap-anywhere">{skill.name}</h2>
            <p className="text-muted text-[13px]">
              {CATEGORIES[skill.category]}, version {version.number}. {skillNote(skill)}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1">
            {skill.is_usable && can("chat.use") && (
              <Button variant="primary" size="sm" onClick={use}>
                <MessageSquare className="size-4" aria-hidden />
                Use in a chat
              </Button>
            )}
            {canChange && (
              <Button size="sm" onClick={() => navigate(`/skills/${skill.id}/edit`)}>
                <Pencil className="size-3.5" aria-hidden />
                Edit
              </Button>
            )}
            {canChange && (
              <IconButton label="Share" onClick={() => setDialog("share")}>
                <Share2 className="size-4" />
              </IconButton>
            )}
            <a
              href={`/api/skills/${skill.id}/export`}
              download
              aria-label="Save as a ZIP file"
              title="Save as a ZIP file"
              className="text-muted hover:bg-hover hover:text-ink grid size-8 place-items-center rounded-lg"
            >
              <Download className="size-4" aria-hidden />
            </a>
            {canChange && (
              <IconButton label="Delete" onClick={() => setDialog("remove")}>
                <Trash2 className="size-4" />
              </IconButton>
            )}
          </div>
        </div>
        <p className="mt-3 wrap-anywhere">{version.description}</p>
      </header>
      <State skill={skill} busy={change.isPending} onSubmit={submit} />
      <VersionView version={version} base={`skills/${skill.id}`} />
      <Projects skill={skill} />
      {skill.versions.length > 1 && (
        <section aria-labelledby="versions">
          <h3 id="versions" className="mb-1.5 font-semibold">
            Versions
          </h3>
          <ul className="divide-y rounded-xl border">
            {skill.versions.map((one) => (
              <li key={one.id} className="flex flex-wrap justify-between gap-2 px-3 py-2">
                <span>
                  Version {one.number}, {formatDateTime(one.created_at)}
                </span>
                <span className="text-muted">{VERSION_STATES[one.status]}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {dialog === "share" && <ShareDialog skill={skill} onClose={() => setDialog(null)} />}
      {dialog === "remove" && (
        <Confirm
          title={`Delete ${skill.name}?`}
          text="Nobody can use it any more. Workflows with this skill will stop at its step."
          action="Delete"
          busy={change.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            change.mutate(
              { path: `skills/${skill.id}`, method: "DELETE" },
              { onSuccess: () => navigate("/skills"), onError: (error) => toast(errorText(error), true) },
            )
          }
        />
      )}
    </div>
  );
}

/** What has to happen before others can use the newest version, or anyone in case of an import. */
function State({ skill, busy, onSubmit }: { skill: Skill; busy: boolean; onSubmit: () => void }) {
  const { version } = skill;
  if (!skill.is_mine || version.status === "approved") return null;
  const imported = version.origin === "imported";
  const older = skill.versions.some((one) => one.status === "approved");
  const effect = imported
    ? "It came from a file, so nobody can use it, not even you, before a reviewer has approved it."
    : version.files.length > 0
    ? "It has files, so nobody can use it, not even you, before a reviewer has approved it."
    : "You can try it out. Others can use it after a reviewer has approved it.";
  return (
    <div className="bg-panel space-y-2 rounded-xl border p-4">
      <p className="font-medium">
        {version.status === "pending" && "This version waits for a review"}
        {version.status === "draft" && "This version is a draft"}
        {version.status === "rejected" && `${version.reviewed_by_name || "A reviewer"} did not approve this version`}
      </p>
      {version.review_note && <p className="wrap-anywhere">“{version.review_note}”</p>}
      <p className="text-muted">
        {effect}
        {older && " Until then the last approved version stays in use for others."}
      </p>
      {version.status === "draft" && (
        <Button variant="primary" size="sm" busy={busy} onClick={onSubmit}>
          Ask for a review
        </Button>
      )}
    </div>
  );
}

function Projects({ skill }: { skill: Skill }) {
  const can = useCan();
  const toast = useToast();
  const projects = useProjects("", 1, 100).data?.results ?? [];
  const change = useChangeSkill<unknown>();
  if (!can("projects.read") || !skill.versions.some((v) => v.status === "approved")) return null;
  const inside = projects.filter((project) => skill.projects.includes(project.id));
  const others = projects.filter((project) => !skill.projects.includes(project.id) && project.level !== "view");
  const set = (project: string, method: "PUT" | "DELETE") =>
    change.mutate({ path: `skills/${skill.id}/projects/${project}`, method }, { onError: (error) => toast(errorText(error), true) });
  return (
    <section aria-labelledby="projects">
      <h3 id="projects" className="mb-1 font-semibold">
        Projects
      </h3>
      <p className="text-muted mb-2">Every member of these projects can use the skill.</p>
      {inside.length > 0 && (
        <ul className="mb-2 divide-y rounded-xl border">
          {inside.map((project) => (
            <li key={project.id} className="flex items-center justify-between gap-2 py-1.5 pr-1.5 pl-3">
              <Link to={`/projects/${project.id}/skills`} className="truncate hover:underline">
                {project.name}
              </Link>
              {project.level !== "view" && (
                <Button size="sm" variant="ghost" onClick={() => set(project.id, "DELETE")}>
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {others.length > 0 && (
        <select
          aria-label="Add to a project"
          className="bg-raised h-9 rounded-lg border px-2"
          value=""
          disabled={change.isPending}
          onChange={(event) => set(event.target.value, "PUT")}
        >
          <option value="">Add to a project…</option>
          {others.map((project) => (
            <option key={project.id} value={project.id}>
              {project.name}
            </option>
          ))}
        </select>
      )}
    </section>
  );
}

const LEVELS: LevelChoice[] = [{ value: "view", label: "Can use it" }];

function ShareDialog({ skill, onClose }: { skill: Skill; onClose: () => void }) {
  const path = `skills/${skill.id}/access`;
  const query = useQuery({ queryKey: ["skills", "access", skill.id], queryFn: () => api<Schema["Access"]>(path) });
  const save = useChangeSkill<unknown>();
  const [draft, setDraft] = useState<Grant[] | null>(null);
  return (
    <Dialog title={`Share ${skill.name}`} onClose={onClose}>
      <QueryState query={query}>
        {(data) => (
          <>
            {save.isError && <Notice tone="danger">{errorText(save.error)}</Notice>}
            <p className="text-muted mb-4">They can use the approved version. Only you can change it.</p>
            <Grants grants={draft ?? data.grants} levels={LEVELS} onChange={setDraft} />
            <div className="mt-5 flex justify-end gap-2">
              <Button onClick={onClose}>Cancel</Button>
              <Button
                variant="primary"
                busy={save.isPending}
                onClick={() => save.mutate({ path, method: "PUT", body: { grants: draft ?? data.grants } }, { onSuccess: onClose })}
              >
                Save
              </Button>
            </div>
          </>
        )}
      </QueryState>
    </Dialog>
  );
}
