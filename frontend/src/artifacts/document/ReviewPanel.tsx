import type { Editor } from "@tiptap/react";
import { useEditorState } from "@tiptap/react";
import { Check, RotateCcw, Trash2, X } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";

import { errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { inputClass } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { IconButton } from "@/ui/IconButton";
import { SidePanel } from "@/ui/SidePanel";
import { QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { type Comment, useChangeComment, useComments } from "../queries";
import { type DocumentContent, type Suggested, suggestionsIn } from "./model";

export interface NewComment {
  from: number;
  to: number;
  quote: string;
}

interface Props {
  editor: Editor;
  artifact: string;
  canEdit: boolean;
  authors: DocumentContent["suggestions"];
  pending: NewComment | null;
  onPending: (comment: NewComment | null) => void;
  onClose: () => void;
}

export function ReviewPanel({ editor, artifact, canEdit, authors, pending, onPending, onClose }: Props) {
  const changes = useEditorState({ editor, selector: ({ editor: e }) => suggestionsIn(e.state.doc) });
  const comments = useComments(artifact);
  const change = useChangeComment(artifact);
  const [showDone, setShowDone] = useState(false);
  const canUse = useCan()("artifacts.use");
  const toast = useToast();
  const fail = (error: unknown) => toast(errorText(error), true);

  const add = (text: string) => {
    const anchor = pending && canEdit ? crypto.randomUUID() : null;
    const quote = pending?.quote.slice(0, 500) ?? "";
    change.mutate(
      { method: "POST", body: { text, anchor, quote } },
      {
        onSuccess: () => {
          if (anchor && pending) editor.commands.markComment(anchor, pending);
          onPending(null);
        },
        onError: fail,
      },
    );
  };
  const ids = [...new Set(changes.map((one) => one.id))];
  return (
    <SidePanel title="Comments and changes" onClose={onClose}>
      {canUse && (
        <NewText
          key={pending ? `${pending.from}-${pending.to}` : "all"}
          label={pending ? "Comment on the selected words" : "Comment on the document"}
          autoFocus={!!pending}
          busy={change.isPending}
          onSend={add}
        >
          {pending && (
            <p className="text-muted line-clamp-2 border-l-2 pl-2 text-[13px]">
              {pending.quote}
            </p>
          )}
        </NewText>
      )}
      <QueryState query={comments}>
        {(all) => {
          const list = inOrder(all.filter((one) => showDone || !one.resolved_at), editor);
          const done = all.filter((one) => one.resolved_at).length;
          return (
            <>
              <ul className="mt-3 space-y-2">
                {list.map((comment) => (
                  <Thread key={comment.id} comment={comment} editor={editor} artifact={artifact} canEdit={canEdit} canUse={canUse} />
                ))}
              </ul>
              {done > 0 && (
                <Button size="sm" variant="ghost" onClick={() => setShowDone(!showDone)}>
                  {showDone ? "Hide what is done" : `Show ${done} done`}
                </Button>
              )}
            </>
          );
        }}
      </QueryState>
      <div className="mt-5 mb-2 flex items-center justify-between">
        <h3 className="font-semibold">Suggested changes</h3>
        {canEdit && ids.length > 1 && (
          <span>
            <Button size="sm" variant="ghost" onClick={() => editor.commands.acceptAllChanges()}>
              Accept all
            </Button>
            <Button size="sm" variant="ghost" onClick={() => editor.commands.rejectAllChanges()}>
              Reject all
            </Button>
          </span>
        )}
      </div>
      {!ids.length && <p className="text-muted text-[13px]">There are none. Turn on “Track changes” to suggest some.</p>}
      <ul className="space-y-2">
        {ids.map((id) => (
          <Change
            key={id}
            parts={changes.filter((one) => one.id === id)}
            by={authors[String(id)]}
            onShow={(pos) => show(editor, pos)}
            actions={
              canEdit && (
                <>
                  <IconButton label="Accept" onClick={() => editor.commands.acceptChange(id)}>
                    <Check className="size-4" />
                  </IconButton>
                  <IconButton label="Reject" onClick={() => editor.commands.rejectChange(id)}>
                    <X className="size-4" />
                  </IconButton>
                </>
              )
            }
          />
        ))}
      </ul>
    </SidePanel>
  );
}

function show(editor: Editor, position: number) {
  editor.commands.setTextSelection(position);
  const { node } = editor.view.domAtPos(position);
  (node instanceof Element ? node : node.parentElement)?.scrollIntoView({ block: "center", behavior: "smooth" });
}

/** Where each comment is in the text. */
function places(editor: Editor) {
  const found = new Map<string, number>();
  editor.state.doc.descendants((node, pos) => {
    for (const mark of node.marks) {
      if (mark.type.name === "comment" && !found.has(mark.attrs.id)) found.set(mark.attrs.id, pos);
    }
  });
  return found;
}

function inOrder(comments: Comment[], editor: Editor) {
  const at = places(editor);
  const place = (comment: Comment) => at.get(comment.anchor ?? "") ?? Infinity;
  return comments.toSorted((a, b) => (place(a) === place(b) ? 0 : place(a) - place(b)));
}

interface ChangeProps {
  parts: Suggested[];
  by?: { author: string; at: string };
  onShow: (position: number) => void;
  actions: ReactNode;
}

const NAMES = { insertion: "Added", deletion: "Deleted", modification: "Formatted" };

function Change({ parts, by, onShow, actions }: ChangeProps) {
  return (
    <li className="bg-raised rounded-lg border p-2.5">
      <button type="button" className="w-full text-left" onClick={() => onShow(parts[0]!.pos)}>
        {parts.map((part) => (
          <span key={part.kind} className="line-clamp-3 block text-[13px]">
            <span className="text-muted">{NAMES[part.kind]}: </span>
            <span className={cn(part.kind === "deletion" && "line-through")}>{part.text || "a break or an object"}</span>
          </span>
        ))}
      </button>
      <div className="flex items-center justify-between">
        <span className="text-muted text-xs">{by && `${by.author}, ${formatDateTime(by.at)}`}</span>
        <span className="flex shrink-0">{actions}</span>
      </div>
    </li>
  );
}

interface ThreadProps {
  comment: Comment;
  editor: Editor;
  artifact: string;
  canEdit: boolean;
  canUse: boolean;
}

function Thread({ comment, editor, artifact, canEdit, canUse }: ThreadProps) {
  const change = useChangeComment(artifact);
  const toast = useToast();
  const [replying, setReplying] = useState(false);
  const fail = { onError: (error: unknown) => toast(errorText(error), true) };
  const position = places(editor).get(comment.anchor ?? "");
  const path = `/${comment.id}`;
  const remove = () =>
    change.mutate(
      { method: "DELETE", path },
      { ...fail, onSuccess: () => canEdit && comment.anchor && editor.commands.unmarkComment(comment.anchor) },
    );
  return (
    <li className={cn("bg-raised rounded-lg border p-2.5", comment.resolved_at && "opacity-70")}>
      {comment.quote && (
        <button
          type="button"
          disabled={position === undefined}
          title={position === undefined ? "These words are no longer in the text" : undefined}
          className="text-muted mb-1.5 line-clamp-2 block w-full border-l-2 pl-2 text-left text-[13px]"
          onClick={() => position !== undefined && show(editor, position)}
        >
          {comment.quote}
        </button>
      )}
      <Said name={comment.author_name} at={comment.created_at} text={comment.text} />
      {comment.replies.map((reply) => (
        <div key={reply.id} className="mt-2 border-t pt-2">
          <Said name={reply.author_name} at={reply.created_at} text={reply.text} />
        </div>
      ))}
      {canUse && (
        <div className="mt-1 flex items-center">
          <Button size="sm" variant="ghost" onClick={() => setReplying(!replying)}>
            Reply
          </Button>
          <span className="ml-auto flex">
            {(comment.is_mine || canEdit) && (
              <IconButton
                label={comment.resolved_at ? "Open again" : "Mark as done"}
                onClick={() => change.mutate({ method: "PATCH", path, body: { resolved: !comment.resolved_at } }, fail)}
              >
                {comment.resolved_at ? <RotateCcw className="size-4" /> : <Check className="size-4" />}
              </IconButton>
            )}
            {comment.is_mine && (
              <IconButton label="Delete the comment" onClick={remove}>
                <Trash2 className="size-4" />
              </IconButton>
            )}
          </span>
        </div>
      )}
      {replying && (
        <NewText
          label="Reply"
          autoFocus
          busy={change.isPending}
          onSend={(text) =>
            change.mutate({ method: "POST", body: { text, parent: comment.id } }, { ...fail, onSuccess: () => setReplying(false) })
          }
        />
      )}
    </li>
  );
}

const Said = ({ name, at, text }: { name: string; at: string; text: string }) => (
  <div className="text-[13px]">
    <span className="font-medium">{name}</span> <span className="text-muted text-xs">{formatDateTime(at)}</span>
    <p className="wrap-anywhere whitespace-pre-wrap">{text}</p>
  </div>
);

interface NewTextProps {
  label: string;
  autoFocus?: boolean;
  busy: boolean;
  onSend: (text: string) => void;
  children?: ReactNode;
}

function NewText({ label, autoFocus, busy, onSend, children }: NewTextProps) {
  const [text, setText] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!text.trim()) return;
    onSend(text.trim());
    setText("");
  };
  return (
    <form onSubmit={submit} className="space-y-2">
      {children}
      <textarea
        aria-label={label}
        placeholder={label}
        autoFocus={autoFocus}
        rows={2}
        maxLength={5000}
        className={inputClass}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      {text.trim() && (
        <Button type="submit" size="sm" variant="primary" busy={busy}>
          Send
        </Button>
      )}
    </form>
  );
}
