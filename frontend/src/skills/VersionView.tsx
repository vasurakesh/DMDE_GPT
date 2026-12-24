import { FileCode, FileText, File as FileIcon, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { Markdown } from "@/chat/Markdown";
import { cn } from "@/ui/cn";
import { formatBytes } from "@/ui/format";
import { QueryState } from "@/ui/State";

import { type SkillVersion, useSkillFile, useTools } from "./queries";

const EFFECTS = { read: "reads", create: "adds something new", change: "changes or deletes, after a question" };

/** Everything that a skill brings along: what it tells the model, what it may use, and its files. */
export function VersionView({ version, base }: { version: SkillVersion; base: string }) {
  const [open, setOpen] = useState<string | null>(null);
  const tools = useTools().data ?? [];
  const warnings = version.findings.filter((finding) => finding.level === "warning");
  const notes = version.findings.filter((finding) => finding.level === "info");
  return (
    <div className="space-y-6">
      {version.findings.length > 0 && (
        <section aria-label="Findings of the automatic check" className="space-y-1.5">
          <h3 className="font-semibold">Findings of the automatic check</h3>
          <ul className="space-y-1">
            {[...warnings, ...notes].map((finding, index) => (
              <li key={index} className="flex items-start gap-2">
                <TriangleAlert
                  className={cn("mt-0.5 size-4 shrink-0", finding.level === "warning" ? "text-warning" : "text-muted")}
                  aria-label={finding.level === "warning" ? "Warning" : "Note"}
                />
                <span className="wrap-anywhere">
                  {finding.path && <code className="mr-1.5">{finding.path}</code>}
                  {finding.text}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label="Tools">
        <h3 className="mb-1.5 font-semibold">What it may use</h3>
        {version.tools.length === 0 ? (
          <p className="text-muted">No tools. It only tells the model how to write.</p>
        ) : (
          <ul className="space-y-1">
            {version.tools.map((name) => {
              const tool = tools.find((t) => t.name === name);
              return (
                <li key={name}>
                  {tool?.title ?? name} <span className="text-muted">{tool && `(${EFFECTS[tool.effect]})`}</span>
                </li>
              );
            })}
          </ul>
        )}
        <p className="text-muted mt-1.5 text-[13px]">
          Every other tool is refused while the skill is in use. The skill never has more rights than the person who uses it.
        </p>
        {version.unknown_tools.length > 0 && (
          <p className="text-warning mt-1.5">Asks for tools that do not exist here: {version.unknown_tools.join(", ")}</p>
        )}
      </section>
      <section aria-label="Instructions">
        <h3 className="mb-1.5 font-semibold">Instructions for the model</h3>
        <div className="max-h-[32rem] overflow-y-auto rounded-xl border p-4">
          <Markdown text={version.instructions} />
        </div>
      </section>
      {version.files.length > 0 && (
        <section aria-label="Files">
          <h3 className="mb-1.5 font-semibold">Files</h3>
          <ul className="divide-y rounded-xl border">
            {version.files.map((file) => {
              const Icon = { script: FileCode, text: FileText, binary: FileIcon }[file.kind];
              return (
                <li key={file.path}>
                  <button
                    type="button"
                    aria-expanded={open === file.path}
                    disabled={file.kind === "binary"}
                    className="hover:bg-hover flex w-full items-center gap-2.5 px-3 py-2 text-left disabled:hover:bg-transparent"
                    onClick={() => setOpen(open === file.path ? null : file.path)}
                  >
                    <Icon className="text-muted size-4 shrink-0" aria-hidden />
                    <span className="min-w-0 flex-1 truncate font-mono text-[13px]">{file.path}</span>
                    <span className="text-muted text-[13px]">
                      {file.kind === "script" ? "Script, " : ""}
                      {formatBytes(file.size)}
                    </span>
                  </button>
                  {open === file.path && <Content base={base} path={file.path} />}
                </li>
              );
            })}
          </ul>
        </section>
      )}
      <dl className="text-muted grid gap-x-4 gap-y-1 text-[13px] sm:grid-cols-[auto_1fr]">
        <dt>Fingerprint (SHA-256)</dt>
        <dd className="font-mono break-all">{version.sha256}</dd>
        {version.license && (
          <>
            <dt>License</dt>
            <dd>{version.license}</dd>
          </>
        )}
        {version.compatibility && (
          <>
            <dt>Needs</dt>
            <dd>{version.compatibility}</dd>
          </>
        )}
      </dl>
    </div>
  );
}

function Content({ base, path }: { base: string; path: string }) {
  return (
    <QueryState query={useSkillFile(base, path)}>
      {(file) => <pre className="bg-code max-h-96 overflow-auto border-t p-3 font-mono text-xs">{file.text}</pre>}
    </QueryState>
  );
}
