import { useQueryClient } from "@tanstack/react-query";
import { FileUp, Plus, Sparkles } from "lucide-react";
import { type ReactNode, useDeferredValue, useRef, useState } from "react";
import { Link, Outlet, useNavigate } from "react-router";

import { errorText } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { inputClass } from "@/ui/Field";
import { Filter } from "@/ui/Filter";
import { Empty, Notice, QueryState } from "@/ui/State";
import { Tabs } from "@/ui/Tabs";

import { CATEGORIES, type Category, type Skill, type SkillBrief, useSkills } from "./queries";

/** Skills and workflows both say how a kind of work is done, so they share a place. */
export function SkillsLayout() {
  const can = useCan();
  if (!can("agents.use") || !can("skills.use")) return <Empty title="Your account cannot use skills and workflows." />;
  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <h1 className="mb-3 text-xl font-semibold">Skills and workflows</h1>
      <Tabs
        label="Skills and workflows"
        tabs={[
          { to: "/skills", label: "Skills" },
          { to: "/workflows", label: "Workflows" },
        ]}
      />
      <Outlet />
    </div>
  );
}

const STATES: Record<SkillBrief["status"], string> = {
  draft: "Draft, only you can use it",
  pending: "Waits for a review",
  approved: "",
  rejected: "Not approved",
};

export function skillNote(skill: SkillBrief): string {
  if (!skill.is_enabled) return "Turned off by an administrator";
  if (skill.is_mine && STATES[skill.status]) return STATES[skill.status];
  if (skill.is_builtin) return "Comes with DMDEGPT";
  return skill.is_mine ? "Yours" : `By ${skill.owner_name}`;
}

export function SkillCard({ skill, action }: { skill: SkillBrief; action?: ReactNode }) {
  return (
    <div className="bg-raised hover:border-accent relative flex h-full flex-col rounded-xl border p-4">
      <Link to={`/skills/${skill.id}`} className="flex items-center gap-2 font-medium after:absolute after:inset-0">
        <Sparkles className="text-accent size-4 shrink-0" aria-hidden />
        <span className="truncate">{skill.name}</span>
      </Link>
      <p className="text-muted mt-1 line-clamp-3">{skill.description}</p>
      <div className="text-muted mt-auto flex items-center justify-between gap-2 pt-3 text-[13px]">
        <span>
          {skillNote(skill)}
          {skill.has_scripts && ", with scripts"}
        </span>
        {action && <span className="relative">{action}</span>}
      </div>
    </div>
  );
}

export function SkillsPage() {
  const query = useSkills();
  const [text, setText] = useState("");
  const [category, setCategory] = useState<Category | "all">("all");
  const search = useDeferredValue(text.trim().toLowerCase());
  const canCreate = useCan()("skills.create");
  const navigate = useNavigate();
  return (
    <>
      <p className="text-muted mb-4">
        A skill teaches an agent one kind of work. In a chat, type / and its name, or let the agent choose.
      </p>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <input
          type="search"
          aria-label="Find a skill"
          placeholder="Find a skill"
          className={`${inputClass} mr-auto max-w-xs`}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        {canCreate && <ImportButton />}
        {canCreate && (
          <Button variant="primary" onClick={() => navigate("/skills/new")}>
            <Plus className="size-4" aria-hidden />
            New skill
          </Button>
        )}
      </div>
      <QueryState query={query}>
        {(skills) => {
          const used = Object.entries(CATEGORIES).filter(([value]) => skills.some((s) => s.category === value));
          const shown = skills.filter(
            (s) => (category === "all" || s.category === category) && `${s.name} ${s.description}`.toLowerCase().includes(search),
          );
          return (
            <>
              <div className="mb-3">
                <Filter
                  label="Category"
                  value={category}
                  onChange={setCategory}
                  choices={[{ value: "all", label: "All" }, ...used.map(([value, label]) => ({ value: value as Category, label }))]}
                />
              </div>
              {shown.length === 0 ? (
                <div className="rounded-xl border border-dashed">
                  <Empty title={skills.length ? "No skill matches" : "There is no skill yet"} />
                </div>
              ) : (
                <ul aria-label="Skills" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {shown.map((skill) => (
                    <li key={skill.id}>
                      <SkillCard skill={skill} />
                    </li>
                  ))}
                </ul>
              )}
            </>
          );
        }}
      </QueryState>
    </>
  );
}

function ImportButton() {
  const input = useRef<HTMLInputElement>(null);
  const [state, setState] = useState<{ busy?: boolean; error?: string }>({});
  const navigate = useNavigate();
  const client = useQueryClient();
  const send = async (file: File) => {
    setState({ busy: true });
    try {
      const made = await upload<Skill>("skills/import", file, () => {});
      void client.invalidateQueries({ queryKey: ["skills"] });
      navigate(`/skills/${made.id}`);
    } catch (error) {
      setState({ error: errorText(error) });
    }
  };
  return (
    <>
      <Button busy={state.busy} onClick={() => input.current?.click()}>
        <FileUp className="size-4" aria-hidden />
        Install from a ZIP file
      </Button>
      <input
        ref={input}
        type="file"
        hidden
        aria-label="ZIP file with a skill"
        accept=".zip"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void send(file);
        }}
      />
      {state.error && (
        <div className="order-last w-full">
          <Notice tone="danger">{state.error}</Notice>
        </div>
      )}
    </>
  );
}
