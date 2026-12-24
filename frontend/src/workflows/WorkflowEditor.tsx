import "@xyflow/react/dist/base.css";

import {
  addEdge,
  Background,
  Controls,
  type Edge,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
} from "@xyflow/react";
import { MoreHorizontal, Play, Trash2 } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { type Run, useChangeRun } from "@/agents/queries";
import { errorText, fieldError } from "@/api/client";
import { useProjects } from "@/projects/queries";
import { Button } from "@/ui/Button";
import { Confirm, Dialog } from "@/ui/Dialog";
import { Field, inputClass, InputField, SelectField } from "@/ui/Field";
import { Menu, MenuItem } from "@/ui/Menu";
import { SidePanel } from "@/ui/SidePanel";
import { Notice, QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { canConnect, EMPTY_GRAPH, type Graph, KIND_NAMES, newEdge, newStep, type NodeKind, type Step, titleOf, toEdges, toGraph } from "./graph";
import { KIND_ICONS, nodeTypes } from "./nodes";
import { useChangeWorkflow, useWorkflow, type Workflow } from "./queries";
import { StepForm } from "./StepForm";

export default function WorkflowEditorPage() {
  const { id } = useParams();
  return id ? <Existing key={id} id={id} /> : <Editor />;
}

function Existing({ id }: { id: string }) {
  return <QueryState query={useWorkflow(id)}>{(workflow) => <Editor workflow={workflow} />}</QueryState>;
}

function Editor({ workflow }: { workflow?: Workflow }) {
  return (
    <ReactFlowProvider>
      <Canvas workflow={workflow} />
    </ReactFlowProvider>
  );
}

const ADDABLE: NodeKind[] = ["agent", "condition", "approval", "output"];

function Canvas({ workflow }: { workflow?: Workflow }) {
  const [params] = useSearchParams();
  const graph = (workflow?.graph as unknown as Graph | undefined) ?? EMPTY_GRAPH;
  const [nodes, setNodes, onNodesChange] = useNodesState<Step>(graph.nodes as Step[]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(toEdges(graph));
  const [about, setAbout] = useState({
    name: workflow?.name ?? "",
    description: workflow?.description ?? "",
    project: workflow?.project ?? params.get("project"),
  });
  const [revision, setRevision] = useState(workflow?.revision);
  const [saved, setSaved] = useState(() => JSON.stringify([about, toGraph(graph.nodes as Step[], toEdges(graph))]));
  const [dialog, setDialog] = useState<"run" | "about" | "remove" | null>(workflow ? null : "about");
  const flow = useReactFlow();
  const toast = useToast();
  const navigate = useNavigate();
  const save = useChangeWorkflow();
  const canEdit = workflow?.can_edit ?? true;
  const chosen = nodes.find((node) => node.selected);
  const now = JSON.stringify([about, toGraph(nodes, edges)]);
  const changed = canEdit && (now !== saved || !workflow);

  useEffect(() => {
    if (!changed) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    addEventListener("beforeunload", warn);
    return () => removeEventListener("beforeunload", warn);
  }, [changed]);

  const store = async (): Promise<Workflow | null> => {
    if (!about.name.trim()) {
      setDialog("about");
      return null;
    }
    const body = { ...about, graph: toGraph(nodes, edges), revision };
    try {
      const made = await save.mutateAsync(workflow ? { id: workflow.id, method: "PUT", body } : { method: "POST", body });
      setSaved(now);
      setRevision(made.revision);
      if (!workflow) navigate(`/workflows/${made.id}`, { replace: true });
      return made;
    } catch {
      return null; // The reason is shown above the steps.
    }
  };
  const run = async () => {
    if (!changed || (await store())) setDialog("run");
  };
  const add = (kind: NodeKind) => {
    const place = chosen ? { x: chosen.position.x, y: chosen.position.y + 160 } : { x: 260, y: Math.max(0, ...nodes.map((n) => n.position.y)) };
    const taken = (y: number) => nodes.some((n) => Math.abs(n.position.x - place.x) < 230 && Math.abs(n.position.y - y) < 110);
    while (taken(place.y)) place.x += 260;
    const made = newStep(kind, nodes, place);
    setNodes([...nodes.map((node) => ({ ...node, selected: false })), { ...made, selected: true }]);
    // The new step goes on from the chosen one. A condition has two ways out, so there the person says which.
    if (chosen && chosen.type !== "condition" && chosen.type !== "output") setEdges([...edges, newEdge(chosen.id, made.id)]);
    setTimeout(() => flow.fitView({ maxZoom: 1, duration: 200 }), 50);
  };
  const connect = (source: string, target: string, branch: string) => {
    if (canConnect(source, target, edges, nodes)) setEdges((old) => addEdge(newEdge(source, target, branch), old));
  };
  const remove = (id: string) => {
    setNodes(nodes.filter((node) => node.id !== id));
    setEdges(edges.filter((edge) => edge.source !== id && edge.target !== id));
  };
  const start = nodes.find((node) => node.type === "input");
  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-2 border-b px-4 py-2">
        <div className="mr-auto min-w-0">
          <nav aria-label="Breadcrumb" className="text-muted text-[13px]">
            <Link to="/workflows" className="hover:text-ink">
              Workflows
            </Link>
          </nav>
          <h1 className="truncate font-semibold">{about.name || "New workflow"}</h1>
        </div>
        {canEdit && <span className="text-muted text-[13px]">{changed ? "Not saved yet" : "Saved"}</span>}
        {canEdit && (
          <Button busy={save.isPending} disabled={!changed} onClick={store}>
            Save
          </Button>
        )}
        <Button variant="primary" disabled={save.isPending} onClick={run}>
          <Play className="size-4" aria-hidden />
          Run
        </Button>
        {canEdit && (
          <Menu
            trigger={
              <Button variant="ghost" size="icon" aria-label="More">
                <MoreHorizontal className="size-4" />
              </Button>
            }
          >
            <MenuItem onSelect={() => setDialog("about")}>Name and project</MenuItem>
            {workflow && (
              <MenuItem danger icon={<Trash2 className="size-4" />} onSelect={() => setDialog("remove")}>
                Delete
              </MenuItem>
            )}
          </Menu>
        )}
      </header>
      {canEdit && (
        <div role="toolbar" aria-label="Add a step" className="flex items-center gap-1 overflow-x-auto border-b px-3 py-1.5">
          <span className="text-muted px-1 text-[13px]">Add:</span>
          {ADDABLE.map((kind) => {
            const Icon = KIND_ICONS[kind];
            return (
              <Button key={kind} size="sm" variant="ghost" onClick={() => add(kind)}>
                <Icon className="size-4" aria-hidden />
                {KIND_NAMES[kind]}
              </Button>
            );
          })}
        </div>
      )}
      {save.isError && (
        <div className="px-4 pt-2">
          <Notice tone="danger">{fieldError(save.error, "graph") ?? errorText(save.error)}</Notice>
        </div>
      )}
      <div className="relative flex min-h-0 flex-1">
        <div className="min-w-0 flex-1">
          <ReactFlow
            aria-label="Steps"
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onBeforeDelete={async ({ nodes: gone }) => canEdit && !gone.some((node) => node.type === "input")}
            isValidConnection={({ source, target }) => canConnect(source, target, edges, nodes)}
            onConnect={({ source, target, sourceHandle }) => connect(source, target, sourceHandle ?? "")}
            nodesDraggable={canEdit}
            nodesConnectable={canEdit}
            fitView
            fitViewOptions={{ maxZoom: 1 }}
          >
            <Background />
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>
        {chosen && canEdit && (
          <SidePanel title={titleOf(chosen)} onClose={() => setNodes(nodes.map((node) => ({ ...node, selected: false })))}>
            <StepForm
              step={chosen}
              steps={nodes}
              edges={edges}
              onChange={(data) => setNodes(nodes.map((node) => (node.id === chosen.id ? { ...node, data: { ...node.data, ...data } } : node)))}
              onConnect={(target, branch) => connect(chosen.id, target, branch)}
              onDisconnect={(id) => setEdges(edges.filter((edge) => edge.id !== id))}
              onRemove={() => remove(chosen.id)}
            />
          </SidePanel>
        )}
      </div>
      {dialog === "about" && (
        <AboutDialog about={about} isNew={!workflow} onSave={(value) => (setAbout(value), setDialog(null))} onClose={() => setDialog(null)} />
      )}
      {dialog === "run" && workflow && <RunDialog id={workflow.id} start={start} onClose={() => setDialog(null)} />}
      {dialog === "remove" && workflow && (
        <Confirm
          title={`Delete ${about.name}?`}
          text="Runs that have started go on. Nobody can start a new one."
          action="Delete"
          busy={save.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            save.mutate(
              { id: workflow.id, method: "DELETE" },
              { onSuccess: () => navigate("/workflows"), onError: (error) => toast(errorText(error), true) },
            )
          }
        />
      )}
    </div>
  );
}

interface About {
  name: string;
  description: string;
  project: string | null;
}

function AboutDialog({ about, isNew, onSave, onClose }: { about: About; isNew: boolean; onSave: (about: About) => void; onClose: () => void }) {
  const [form, setForm] = useState(about);
  const projects = useProjects("", 1, 100).data?.results.filter((p) => p.level !== "view" || p.id === about.project) ?? [];
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSave({ ...form, name: form.name.trim() });
  };
  return (
    <Dialog title={isNew ? "New workflow" : "Name and project"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <InputField label="Name" required maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <InputField label="Description" maxLength={500} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        {projects.length > 0 && (
          <SelectField
            label="Project"
            hint="Its members can run the workflow, and its steps use the sources of the project."
            value={form.project ?? ""}
            onChange={(e) => setForm({ ...form, project: e.target.value || null })}
          >
            <option value="">None, only for you</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </SelectField>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary">
            {isNew ? "Go on" : "Apply"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function RunDialog({ id, start, onClose }: { id: string; start?: Step; onClose: () => void }) {
  const fields = start?.data.fields ?? [];
  const [values, setValues] = useState<Record<string, string>>({});
  const run = useChangeRun<Run>();
  const navigate = useNavigate();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run.mutate({ path: `workflows/${id}/runs`, body: { values } }, { onSuccess: (made) => navigate(`/runs/${made.id}`) });
  };
  return (
    <Dialog title="Run the workflow" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {run.isError && <Notice tone="danger">{errorText(run.error)}</Notice>}
        {fields.length === 0 && <p className="text-muted">There is nothing to fill in.</p>}
        {fields.map((field) => (
          <Field key={field.name} label={field.label || field.name}>
            {(props) => {
              const shared = {
                ...props,
                className: inputClass,
                value: values[field.name] ?? "",
                onChange: (e: { target: { value: string } }) => setValues({ ...values, [field.name]: e.target.value }),
              };
              return field.long ? <textarea rows={6} {...shared} /> : <input {...shared} />;
            }}
          </Field>
        ))}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={run.isPending}>
            Start
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
