import "./document.css";

import { isSuggestChangesEnabled } from "@handlewithcare/prosemirror-suggest-changes";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import { MessageSquareText, Sparkles } from "lucide-react";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { errorText, type Schema } from "@/api/client";
import { upload } from "@/api/upload";
import { useCan, useMe } from "@/auth/session";
import { Button } from "@/ui/Button";
import { Dialog } from "@/ui/Dialog";
import { InputField } from "@/ui/Field";
import { useToast } from "@/ui/Toast";

import type { EditorProps } from "../editor";
import { DocumentAssistant } from "./DocumentAssistant";
import { type DocumentContent, FIRST_PAGE, inPixels, type PageSetup, pageWidth, suggestionsIn } from "./model";
import { PageDialog } from "./PageDialog";
import { type NewComment, ReviewPanel } from "./ReviewPanel";
import { extensions } from "./schema";
import { Target } from "./target";
import { DocumentToolbar } from "./Toolbar";

type Panel = "review" | "ai" | null;

export default function DocumentEditor({ artifact, content, canEdit, onChange }: EditorProps<DocumentContent>) {
  const [page, setPage] = useState<PageSetup>({ ...FIRST_PAGE, ...content.page });
  const pageNow = useRef(page);
  const [authors, setAuthors] = useState(content.suggestions ?? {});
  const authorsNow = useRef(authors);
  const [panel, setPanel] = useState<Panel>(null);
  const [dialog, setDialog] = useState<"page" | "link" | null>(null);
  const [pending, setPending] = useState<NewComment | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const me = useMe();
  const canUse = useCan()("artifacts.use");
  const toast = useToast();

  const addPictures = useCallback(
    async (files: File[], place?: number): Promise<void> => {
      for (const file of files) {
        try {
          const made = await upload<Schema["ArtifactFile"]>(`artifacts/${artifact.id}/files`, file, () => undefined);
          const picture = { type: "image", attrs: { asset: made.id, alt: file.name.replace(/\.[^.]+$/, "") } };
          const chain = editorNow.current?.chain().focus();
          if (place === undefined) chain?.insertContent(picture).run();
          else chain?.insertContentAt(place, picture).run();
        } catch (error) {
          toast(`${file.name}: ${errorText(error)}`, true);
        }
      }
    },
    [artifact.id, toast],
  );
  const [, setIsReady] = useState(false);
  const parts = useMemo(() => [...extensions(artifact.id), Target], [artifact.id]);
  const editor = useEditor({
    extensions: parts,
    content: content.doc,
    editable: canEdit,
    shouldRerenderOnTransaction: false,
    editorProps: {
      attributes: { "aria-label": "Text of the document", role: "textbox", "aria-multiline": "true" },
      handlePaste: (_view, event) => {
        const files = pictures(event.clipboardData);
        // Word puts a picture of the text beside the text itself. The text is what is wanted.
        if (!files.length || event.clipboardData?.types.includes("text/html")) return false;
        void addPictures(files);
        return true;
      },
      handleDrop: (view, event, _slice, moved) => {
        const files = moved ? [] : pictures(event.dataTransfer);
        if (!files.length) return false;
        event.preventDefault();
        void addPictures(files, view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos);
        return true;
      },
    },
    // The number of words is known only now, and has to be shown.
    onCreate: () => setIsReady(true),
    onUpdate: () => save(),
  });
  const editorNow = useRef(editor);
  editorNow.current = editor;

  const save = () => {
    const { current } = editorNow;
    if (!current) return;
    authorsNow.current = withAuthors(authorsNow.current, suggestionsIn(current.state.doc), me.display_name || me.username);
    setAuthors(authorsNow.current);
    onChange(() => ({ doc: current.getJSON(), page: pageNow.current, suggestions: authorsNow.current }));
  };
  useEffect(() => {
    editor?.setEditable(canEdit, false);
  }, [editor, canEdit]);

  const { tracking, words } = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      tracking: !!e && isSuggestChangesEnabled(e.state),
      words: (e?.storage.characterCount?.words?.() as number | undefined) ?? 0,
    }),
  }) ?? { tracking: false, words: 0 };
  if (!editor) return null;

  const comment = () => {
    const { from, to } = editor.state.selection;
    setPending({ from, to, quote: editor.state.doc.textBetween(from, to, " ") });
    setPanel("review");
  };
  const margin = inPixels(page.margin);
  const toggle = (which: Panel) => setPanel(panel === which ? null : which);
  return (
    <div className="relative flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        {canEdit && (
          <DocumentToolbar
            editor={editor}
            tracking={tracking}
            panel={panel}
            onImage={() => picker.current?.click()}
            onLink={() => setDialog("link")}
            onPage={() => setDialog("page")}
            onComment={comment}
            onPanel={() => toggle("review")}
          />
        )}
        <div className="bg-panel min-h-0 flex-1 overflow-auto p-4 md:p-6">
          <div
            className="paper mx-auto max-w-full shadow-md max-sm:!px-5"
            style={{ width: pageWidth(page), padding: margin }}
            onClick={(event) => event.target === event.currentTarget && canEdit && editor.commands.focus("end")}
          >
            {page.header && <p className="page-text -mt-8 mb-5">{page.header}</p>}
            <EditorContent editor={editor} />
            {(page.footer || page.numbers) && (
              <p className="page-text mt-6 flex justify-between border-t pt-2">
                <span>{page.footer}</span>
                {page.numbers && <span>Page number</span>}
              </p>
            )}
          </div>
        </div>
        <div className="text-muted flex items-center gap-2 border-t px-3 py-1 text-[13px]">
          <span>{words === 1 ? "1 word" : `${words} words`}</span>
          <span className="ml-auto" />
          {!canEdit && (
            <Button size="sm" variant="ghost" onClick={() => toggle("review")}>
              <MessageSquareText className="size-4" aria-hidden />
              Comments
            </Button>
          )}
          {canEdit && canUse && (
            <Button size="sm" variant={panel === "ai" ? "secondary" : "ghost"} aria-pressed={panel === "ai"} onClick={() => toggle("ai")}>
              <Sparkles className="text-accent size-4" aria-hidden />
              AI help
            </Button>
          )}
        </div>
      </div>
      {panel === "review" && (
        <ReviewPanel
          editor={editor}
          artifact={artifact.id}
          canEdit={canEdit}
          authors={authors}
          pending={pending}
          onPending={setPending}
          onClose={() => toggle("review")}
        />
      )}
      {panel === "ai" && canEdit && (
        <DocumentAssistant editor={editor} artifact={artifact} tracking={tracking} onClose={() => toggle("ai")} />
      )}
      {dialog === "page" && (
        <PageDialog
          page={page}
          onClose={() => setDialog(null)}
          onSave={(next) => {
            pageNow.current = next;
            setPage(next);
            save();
          }}
        />
      )}
      {dialog === "link" && (
        <LinkDialog
          first={(editor.getAttributes("link").href as string) ?? ""}
          onClose={() => setDialog(null)}
          onSave={(href) => {
            const chain = editor.chain().focus().extendMarkRange("link");
            if (href) chain.setLink({ href }).run();
            else chain.unsetLink().run();
          }}
        />
      )}
      <input
        ref={picker}
        type="file"
        aria-label="Picture"
        accept="image/png,image/jpeg,image/gif,image/webp"
        multiple
        className="hidden"
        onChange={(event) => {
          void addPictures([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
    </div>
  );
}

const pictures = (data: DataTransfer | null) => [...(data?.files ?? [])].filter((file) => file.type.startsWith("image/"));

/** Who suggested what. Those that were accepted or rejected leave the list. */
function withAuthors(known: DocumentContent["suggestions"], changes: { id: number | string }[], author: string) {
  const at = new Date().toISOString();
  return Object.fromEntries(changes.map(({ id }) => [String(id), known[String(id)] ?? { author, at }]));
}

function LinkDialog({ first, onSave, onClose }: { first: string; onSave: (href: string) => void; onClose: () => void }) {
  const [href, setHref] = useState(first);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const address = href.trim();
    onSave(!address || /^(https?:|mailto:|tel:)/i.test(address) ? address : `https://${address}`);
    onClose();
  };
  return (
    <Dialog title="Link" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <InputField label="Address" autoFocus placeholder="https://" value={href} onChange={(e) => setHref(e.target.value)} />
        <div className="flex justify-end gap-2">
          {first && (
            <Button
              onClick={() => {
                onSave("");
                onClose();
              }}
            >
              Remove the link
            </Button>
          )}
          <Button type="submit" variant="primary" disabled={!href.trim()}>
            Apply
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
