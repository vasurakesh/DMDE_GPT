import { useState } from "react";
import { Link, Outlet, useOutletContext, useParams } from "react-router";

import { RunList } from "@/agents/RunList";
import { ArtifactList } from "@/artifacts/ArtifactsPage";
import { LEARNING_KINDS, STUDIO_KINDS } from "@/artifacts/kinds";
import { useCan } from "@/auth/session";
import { NewChat } from "@/chat/NewChatPage";
import { ConversationList } from "@/layout/ConversationList";
import { MemoryList } from "@/memory/MemoryList";
import { NoteList } from "@/memory/NoteList";
import { SkillCard } from "@/skills/SkillsPage";
import { useSkills } from "@/skills/queries";
import { formatDateTime } from "@/ui/format";
import { Empty, QueryState } from "@/ui/State";
import { Pager } from "@/ui/Table";
import { Tabs } from "@/ui/Tabs";

import { WorkflowList } from "@/workflows/WorkflowsPage";

import { type ProjectDetail, useActivity, useProject } from "./queries";

const useThisProject = () => useOutletContext<ProjectDetail>();

export function ProjectLayout() {
  const { id = "" } = useParams();
  const can = useCan();
  return (
    <QueryState query={useProject(id)}>
      {(project) => (
        <div key={id} className="mx-auto max-w-4xl px-4 py-6">
          <nav aria-label="Breadcrumb" className="text-muted mb-1 text-[13px]">
            <Link to="/projects" className="hover:text-ink">
              Projects
            </Link>
          </nav>
          <h1 className="text-xl font-semibold wrap-anywhere">{project.name}</h1>
          {project.description && <p className="text-muted">{project.description}</p>}
          <div className="mt-4">
            <Tabs
              label="Project"
              tabs={[
                { to: `/projects/${id}`, label: "Chats", end: true },
                ...(can("knowledge.read") ? [{ to: `/projects/${id}/sources`, label: "Sources" }] : []),
                ...(can("artifacts.read") ? [{ to: `/projects/${id}/artifacts`, label: "Artifacts" }] : []),
                { to: `/projects/${id}/notes`, label: "Notes" },
                ...(can("agents.use") && can("skills.use") ? [{ to: `/projects/${id}/skills`, label: "Skills and workflows" }] : []),
                { to: `/projects/${id}/memory`, label: "Memory" },
                { to: `/projects/${id}/activity`, label: "Activity" },
                { to: `/projects/${id}/settings`, label: "Settings" },
              ]}
            />
          </div>
          <Outlet context={project} />
        </div>
      )}
    </QueryState>
  );
}

export function ProjectChats() {
  const project = useThisProject();
  const can = useCan();
  return (
    <>
      {can("chat.use") && <NewChat project={project} />}
      <section aria-labelledby="project-chats" className="mt-8">
        <h2 id="project-chats" className="mb-1 font-semibold">
          Your chats
        </h2>
        <p className="text-muted mb-3">Other members cannot see them. Keep an answer as a note to share it.</p>
        <ConversationList project={project.id} />
      </section>
    </>
  );
}

export function ProjectArtifacts() {
  const project = useThisProject();
  return <ArtifactList kinds={[...STUDIO_KINDS, ...LEARNING_KINDS]} project={project.id} canEdit={project.level !== "view"} />;
}

export function ProjectNotes() {
  const project = useThisProject();
  return <NoteList project={project.id} canEdit={project.level !== "view"} />;
}

export function ProjectSkills() {
  const project = useThisProject();
  const canEdit = project.level !== "view";
  return (
    <div className="space-y-8">
      <section aria-labelledby="project-skills">
        <h2 id="project-skills" className="mb-1 font-semibold">
          Skills
        </h2>
        <p className="text-muted mb-3">
          Every member can use these. {canEdit && "To add one, open it under Skills and choose this project."}
        </p>
        <QueryState query={useSkills(project.id)}>
          {(skills) =>
            skills.length === 0 ? (
              <div className="rounded-xl border border-dashed">
                <Empty title="No skill belongs to this project yet" />
              </div>
            ) : (
              <ul className="grid gap-3 sm:grid-cols-2">
                {skills.map((skill) => (
                  <li key={skill.id}>
                    <SkillCard skill={skill} />
                  </li>
                ))}
              </ul>
            )
          }
        </QueryState>
      </section>
      <section aria-labelledby="project-workflows">
        <h2 id="project-workflows" className="mb-3 font-semibold">
          Workflows
        </h2>
        <WorkflowList project={project.id} canCreate={canEdit} />
      </section>
      <section aria-labelledby="project-runs">
        <h2 id="project-runs" className="mb-1 font-semibold">
          Your work with agents in this project
        </h2>
        <p className="text-muted mb-3">Other members cannot see it. What it saves belongs to the project.</p>
        <RunList filter={{ project: project.id, kind: "research,analysis,workflow" }} empty="There is none yet" />
      </section>
    </div>
  );
}

export function ProjectMemory() {
  const project = useThisProject();
  return (
    <>
      <p className="text-muted mb-4">
        {project.use_memory
          ? "Answers in this project know what is switched on here, whoever asks. Nothing is added by itself."
          : "Answers do not use this at the moment. It is turned off in the settings of the project."}
      </p>
      <MemoryList place={{ scope: "project", project: project.id }} canEdit={project.level !== "view"} />
    </>
  );
}

export function ProjectActivity() {
  const project = useThisProject();
  const [page, setPage] = useState(1);
  return (
    <QueryState query={useActivity(project.id, page)}>
      {(data) =>
        data.results.length === 0 ? (
          <Empty title="Nothing has happened yet" />
        ) : (
          <>
            <ol aria-label="Activity" className="divide-y rounded-xl border">
              {data.results.map((entry) => (
                <li key={entry.id} className="flex flex-wrap items-baseline gap-x-3 px-3 py-2.5">
                  <span className="min-w-0 flex-1 wrap-anywhere">
                    <span className="font-medium">{entry.actor_name || "Someone"}</span> {entry.action_text}{" "}
                    {entry.subject && <span className="font-medium">{entry.subject}</span>}
                  </span>
                  <time dateTime={entry.created_at} className="text-muted text-[13px]">
                    {formatDateTime(entry.created_at)}
                  </time>
                </li>
              ))}
            </ol>
            <Pager page={page} data={data} onChange={setPage} />
          </>
        )
      }
    </QueryState>
  );
}
