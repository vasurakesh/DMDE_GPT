import { Download, Ellipsis, FolderInput, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router";

import { errorText } from "@/api/client";
import { useCan } from "@/auth/session";
import {
  type Conversation,
  useConversations,
  useDeleteConversation,
  useUpdateConversation,
} from "@/chat/queries";
import { MoveDialog } from "@/projects/MoveDialog";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { Confirm, Dialog } from "@/ui/Dialog";
import { InputField } from "@/ui/Field";
import { Menu, MenuItem, MenuSeparator } from "@/ui/Menu";
import { Empty, LoadError, Loading } from "@/ui/State";
import { useToast } from "@/ui/Toast";

import { groupByAge } from "./groups";

interface ListProps {
  search?: string;
  /** Only the chats of this project. */
  project?: string;
}

export function ConversationList({ search = "", project }: ListProps) {
  const query = useConversations(search, project);
  if (query.isError && !query.data) return <LoadError error={query.error} onRetry={query.refetch} />;
  if (!query.data) return <Loading />;
  const chats = query.data.pages.flatMap((page) => page.results);
  if (chats.length === 0) {
    return search ? (
      <Empty title="Nothing found">No chat contains “{search}”.</Empty>
    ) : (
      <Empty title="No chats yet">Your conversations will be listed here.</Empty>
    );
  }
  return (
    <>
      {groupByAge(chats).map(([label, items]) => (
        <section key={label} aria-label={label} className="mb-4">
          <h2 className="text-muted px-2.5 pb-1 text-xs font-medium">{label}</h2>
          <ul>
            {items.map((chat) => (
              <Row key={chat.id} chat={chat} showProject={!project} />
            ))}
          </ul>
        </section>
      ))}
      {query.hasNextPage && (
        <Button variant="ghost" className="w-full" busy={query.isFetchingNextPage} onClick={() => query.fetchNextPage()}>
          Show more
        </Button>
      )}
    </>
  );
}

function Row({ chat, showProject }: { chat: Conversation; showProject: boolean }) {
  const [dialog, setDialog] = useState<"rename" | "delete" | "move" | null>(null);
  const can = useCan();
  const canUse = can("chat.use");
  const update = useUpdateConversation();
  const toast = useToast();
  const title = chat.title || "New chat";
  const icon = "size-4";
  return (
    <li className="group relative">
      <NavLink
        to={`/c/${chat.id}`}
        className={({ isActive }) =>
          cn("hover:bg-hover block rounded-lg py-2 pr-9 pl-2.5", isActive && "bg-hover font-medium")
        }
      >
        <span className="block truncate">{title}</span>
        {showProject && chat.project_name && (
          <span className="text-muted block truncate text-xs font-normal">{chat.project_name}</span>
        )}
      </NavLink>
      <Menu
        trigger={
          <button
            type="button"
            aria-label={`Options for ${title}`}
            className="text-muted hover:text-ink absolute top-1 right-1 grid size-7 place-items-center rounded-md opacity-0 group-hover:opacity-100 focus-visible:opacity-100 data-[state=open]:opacity-100 pointer-coarse:opacity-100"
          >
            <Ellipsis className={icon} />
          </button>
        }
      >
        {canUse && (
          <>
            <MenuItem
              icon={chat.is_pinned ? <PinOff className={icon} /> : <Pin className={icon} />}
              onSelect={() =>
                update.mutate(
                  { id: chat.id, is_pinned: !chat.is_pinned },
                  { onError: (error) => toast(errorText(error), true) },
                )
              }
            >
              {chat.is_pinned ? "Unpin" : "Pin"}
            </MenuItem>
            <MenuItem icon={<Pencil className={icon} />} onSelect={() => setDialog("rename")}>
              Rename
            </MenuItem>
            {!chat.project && can("projects.read") && (
              <MenuItem icon={<FolderInput className={icon} />} onSelect={() => setDialog("move")}>
                Move to a project
              </MenuItem>
            )}
          </>
        )}
        <MenuItem
          icon={<Download className={icon} />}
          onSelect={() => window.location.assign(`/api/conversations/${chat.id}/export`)}
        >
          Export as Markdown
        </MenuItem>
        {canUse && (
          <>
            <MenuSeparator />
            <MenuItem danger icon={<Trash2 className={icon} />} onSelect={() => setDialog("delete")}>
              Delete
            </MenuItem>
          </>
        )}
      </Menu>
      {dialog === "rename" && <Rename chat={chat} onClose={() => setDialog(null)} />}
      {dialog === "move" && <MoveDialog chat={chat} onClose={() => setDialog(null)} />}
      {dialog === "delete" && <Delete chat={chat} title={title} onClose={() => setDialog(null)} />}
    </li>
  );
}

function Rename({ chat, onClose }: { chat: Conversation; onClose: () => void }) {
  const [title, setTitle] = useState(chat.title ?? "");
  const update = useUpdateConversation();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    update.mutate({ id: chat.id, title }, { onSuccess: onClose });
  };
  return (
    <Dialog title="Rename chat" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <InputField
          label="Name"
          required
          maxLength={200}
          value={title}
          error={update.isError ? errorText(update.error) : undefined}
          onChange={(e) => setTitle(e.target.value)}
        />
        <div className="flex justify-end">
          <Button type="submit" variant="primary" busy={update.isPending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function Delete({ chat, title, onClose }: { chat: Conversation; title: string; onClose: () => void }) {
  const remove = useDeleteConversation();
  const toast = useToast();
  const navigate = useNavigate();
  const { id: openId } = useParams();
  const confirm = () => {
    if (openId === chat.id) navigate("/");
    remove.mutate(chat.id, {
      onSuccess: () => toast("The chat was deleted."),
      onError: (error) => toast(errorText(error), true),
      onSettled: onClose,
    });
  };
  return (
    <Confirm
      title="Delete this chat?"
      text={`“${title}” will disappear from your history. It is erased for good after the retention period.`}
      action="Delete"
      busy={remove.isPending}
      onConfirm={confirm}
      onClose={onClose}
    />
  );
}
