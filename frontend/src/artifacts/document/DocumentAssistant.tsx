import type { Editor } from "@tiptap/react";
import { useEditorState } from "@tiptap/react";
import { useEffect, useRef } from "react";

import { Markdown } from "@/chat/Markdown";
import { Button } from "@/ui/Button";

import { type Ask, Assistant, TextActions } from "../Assistant";
import type { Artifact } from "../queries";
import { insertAfter, markTarget, replaceWith, type Selected, selected, targetOf, toMarkdown } from "./target";

const EXTRA = [
  ["format", "Give it structure"],
  ["continue", "Continue writing"],
] as const;
/** Enough to go on from, and little enough for a small model. */
const BEFORE = 6000;

interface Props {
  editor: Editor;
  artifact: Artifact;
  tracking: boolean;
  onClose: () => void;
}

export function DocumentAssistant({ editor, artifact, tracking, onClose }: Props) {
  const hasSelection = useEditorState({ editor, selector: ({ editor: e }) => !e.state.selection.empty });
  // What the request was about. Null means a new text at the cursor.
  const about = useRef<Pick<Selected, "isInline"> | null>(null);
  useEffect(() => () => markTarget(editor, null), [editor]);

  const build = (action: string, instruction: string): Ask | string => {
    if (action === "continue") {
      const { doc, selection } = editor.state;
      about.current = null;
      markTarget(editor, null);
      const text = toMarkdown(doc.cut(0, selection.to).toJSON()).slice(-BEFORE);
      return text.trim() ? { action, text } : "There is no text before the cursor yet.";
    }
    const part = selected(editor);
    // A free request without a selection writes something new.
    if (!part && action === "custom") {
      about.current = null;
      markTarget(editor, null);
      return { action, instruction };
    }
    const whole = { from: 0, to: editor.state.doc.content.size, isInline: false, text: toMarkdown(editor.getJSON()) };
    const target = part ?? whole;
    if (!target.text.trim()) return "There is no text here yet.";
    about.current = target;
    markTarget(editor, target);
    return { action, instruction, text: target.text };
  };
  const finish = (done: () => void) => {
    markTarget(editor, null);
    about.current = null;
    done();
  };
  return (
    <Assistant
      artifact={artifact}
      label="What should the AI do?"
      placeholder={hasSelection ? "Change the selected text: for example, turn it into a table" : "Write something new: for example, a paragraph about the schedule"}
      onAsk={(instruction) => build("custom", instruction)}
      onClose={onClose}
      result={(result, done) => {
        const text = result.markdown as string;
        const where = about.current;
        const below = () => {
          insertAfter(editor, text, where ? (targetOf(editor)?.to ?? editor.state.selection.to) : editor.state.selection.to);
          finish(done);
        };
        return (
          <>
            <div className="max-h-96 overflow-y-auto text-[13px]">
              <Markdown text={text} />
            </div>
            <div className="flex flex-wrap gap-2">
              {where && (
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    const range = targetOf(editor);
                    if (range) replaceWith(editor, text, { from: range.from, to: range.to, isInline: where.isInline });
                    finish(done);
                  }}
                >
                  Replace
                </Button>
              )}
              <Button size="sm" variant={where ? "secondary" : "primary"} onClick={below}>
                {where ? "Insert below" : "Insert"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => finish(done)}>
                Discard
              </Button>
            </div>
            {tracking && <p className="text-muted text-[13px]">It becomes a suggested change, because changes are tracked.</p>}
          </>
        );
      }}
    >
      {(ask, busy) => (
        <div className="space-y-2">
          <p className="text-muted text-[13px]">{hasSelection ? "For the selected text:" : "For the whole document. Select a part to work on only that:"}</p>
          <TextActions extra={EXTRA} busy={busy} onPick={(action, instruction) => ask(() => build(action, instruction))} />
        </div>
      )}
    </Assistant>
  );
}
