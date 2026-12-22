import { Code, FileCode, Play, Redo2, Sparkles, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";

import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { Notice } from "@/ui/State";
import { Toolbar, ToolButton, ToolGap } from "@/ui/ToolButton";
import { useHistory, useUndoKeys } from "@/ui/useHistory";

import { Assistant } from "../Assistant";
import type { EditorProps } from "../editor";
import { downloadBlob, fileName } from "../queries";
import { AppFrame, standalone } from "./AppFrame";

interface AppContent {
  html: string;
}

export default function AppEditor({ artifact, content, canEdit, onChange, onDownloads }: EditorProps<AppContent>) {
  const history = useHistory(content.html, (html) => onChange(() => ({ html })));
  const html = history.now;
  const [showCode, setShowCode] = useState(false);
  const [ai, setAi] = useState(!html && canEdit);
  // A proposal of the model runs in place of the app until it is accepted.
  const [proposal, setProposal] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const [round, setRound] = useState(0);
  const canUse = useCan()("artifacts.use");
  useUndoKeys(history, canEdit && !showCode);
  const running = proposal ?? html;

  useEffect(() => {
    onDownloads(html ? [{ label: "Web page (.html)", Icon: FileCode, run: async () => downloadBlob(new Blob([await standalone(html)], { type: "text/html" }), fileName(artifact.title, "html")) }] : []);
    return () => onDownloads([]);
  }, [html, artifact.title, onDownloads]);
  useEffect(() => setProblem(""), [running, round]);

  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <Toolbar label="App">
          <ToolButton label="Start again" disabled={!running || showCode} onClick={() => setRound(round + 1)}>
            <Play className="size-4" />
          </ToolButton>
          <ToolButton label="Code" active={showCode} disabled={proposal !== null} onClick={() => setShowCode(!showCode)}>
            <Code className="size-4" />
            <span className="max-sm:sr-only">Code</span>
          </ToolButton>
          {canEdit && (
            <>
              <ToolGap />
              <ToolButton label="Undo" disabled={!history.canUndo || proposal !== null} onClick={history.undo}>
                <Undo2 className="size-4" />
              </ToolButton>
              <ToolButton label="Redo" disabled={!history.canRedo || proposal !== null} onClick={history.redo}>
                <Redo2 className="size-4" />
              </ToolButton>
            </>
          )}
          <span className="text-muted ml-auto text-[13px] max-md:hidden">Runs in a closed frame, without access to your data or the network</span>
          {canEdit && canUse && (
            <Button size="sm" variant={ai ? "secondary" : "ghost"} aria-pressed={ai} onClick={() => setAi(!ai)}>
              <Sparkles className="text-accent size-4" aria-hidden />
              AI help
            </Button>
          )}
        </Toolbar>
        {proposal !== null && (
          <p role="status" className="bg-accent-soft border-b px-3 py-1.5">
            This is the proposal. Try it, and then keep or discard it.
          </p>
        )}
        {problem && !showCode && (
          <div className="border-b p-2">
            <Notice tone="warning">The app reported an error: {problem}</Notice>
          </div>
        )}
        <div className="min-h-0 flex-1">
          {showCode ? (
            <textarea
              aria-label="Code of the app"
              spellCheck={false}
              readOnly={!canEdit}
              className="bg-code size-full resize-none p-4 font-mono text-[13px] leading-relaxed whitespace-pre outline-none"
              value={html}
              onChange={(e) => history.set(e.target.value, "code")}
            />
          ) : running ? (
            <AppFrame key={round} html={running} title={artifact.title} onError={setProblem} />
          ) : (
            <p className="text-muted p-10 text-center">There is no app yet. Describe one to the AI, or write the code yourself.</p>
          )}
        </div>
      </div>
      {ai && canEdit && (
        <Assistant
          artifact={artifact}
          label={html ? "What should change?" : "What should the app do?"}
          placeholder={html ? "For example: add a button that clears all fields" : "For example: convert between bar, psi and pascal"}
          submit={html ? "Change the app" : "Write the app"}
          onAsk={(instruction) => {
            setProposal(null);
            setShowCode(false);
            return { action: "change", instruction: problem ? `${instruction}\n\nThe app now reports this error: ${problem}` : instruction };
          }}
          onClose={() => {
            setAi(false);
            setProposal(null);
          }}
          result={(result, done) => (
            <Proposal
              html={result.html as string}
              onShow={setProposal}
              onKeep={(next) => {
                history.set(next);
                setProposal(null);
                done();
              }}
              onDiscard={() => {
                setProposal(null);
                done();
              }}
            />
          )}
        />
      )}
    </div>
  );
}

interface ProposalProps {
  html: string;
  onShow: (html: string) => void;
  onKeep: (html: string) => void;
  onDiscard: () => void;
}

function Proposal({ html, onShow, onKeep, onDiscard }: ProposalProps) {
  useEffect(() => onShow(html), [html, onShow]);
  return (
    <>
      <p>The new app is on the left. Try it before you keep it.</p>
      <div className="flex gap-2">
        <Button size="sm" variant="primary" onClick={() => onKeep(html)}>
          Keep it
        </Button>
        <Button size="sm" variant="ghost" onClick={onDiscard}>
          Discard
        </Button>
      </div>
    </>
  );
}
