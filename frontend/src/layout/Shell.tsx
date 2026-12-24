import {
  BellRing,
  BookOpen,
  FolderKanban,
  GraduationCap,
  LogOut,
  Menu as MenuIcon,
  Microscope,
  NotebookPen,
  PanelLeft,
  Search,
  Settings,
  Shapes,
  ShieldCheck,
  Sparkles,
  SquarePen,
} from "lucide-react";
import { Dialog } from "radix-ui";
import { useDeferredValue, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { adminPages } from "@/admin/pages";
import { useApprovals } from "@/agents/queries";
import { useCan, useMe, useSignOut } from "@/auth/session";
import { Button } from "@/ui/Button";
import { cn } from "@/ui/cn";
import { IconButton } from "@/ui/IconButton";
import { Logo } from "@/ui/Logo";
import { Menu, MenuChoices, MenuItem, MenuSeparator } from "@/ui/Menu";
import { type Theme, useTheme } from "@/ui/useTheme";

import { ConversationList } from "./ConversationList";

export function Shell() {
  const [open, setOpen] = useState(() => localStorage.getItem("sidebar") !== "closed");
  const [drawer, setDrawer] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setDrawer(false), [pathname]);
  const toggle = () => {
    localStorage.setItem("sidebar", open ? "closed" : "open");
    setOpen(!open);
  };
  return (
    <div className="flex h-dvh">
      {open && (
        <aside aria-label="Sidebar" className="bg-panel w-68 shrink-0 border-r max-md:hidden">
          <Sidebar onCollapse={toggle} />
        </aside>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className={cn("flex h-13 shrink-0 items-center gap-1 px-3", open && "md:hidden")}>
          <IconButton label="Open sidebar" className="max-md:hidden" onClick={toggle}>
            <PanelLeft className="size-4.5" />
          </IconButton>
          <IconButton label="Open menu" className="md:hidden" onClick={() => setDrawer(true)}>
            <MenuIcon className="size-4.5" />
          </IconButton>
          <Link to="/" className="font-semibold">
            DMDEGPT
          </Link>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
      <Dialog.Root open={drawer} onOpenChange={setDrawer}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-30 bg-black/40 md:hidden" />
          <Dialog.Content
            aria-describedby={undefined}
            className="bg-panel fixed inset-y-0 left-0 z-30 w-72 border-r md:hidden"
          >
            <Dialog.Title className="sr-only">Menu</Dialog.Title>
            <Sidebar onCollapse={() => setDrawer(false)} />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}

function Sidebar({ onCollapse }: { onCollapse: () => void }) {
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const can = useCan();
  const waiting = useApprovals().data?.length;
  const { pathname } = useLocation();
  const adminPage = adminPages.find((page) => can(page.permission));
  const link = "hover:bg-hover flex items-center gap-2.5 rounded-lg px-2.5 py-2";
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-13 items-center justify-between pr-2 pl-4">
        <Link to="/" className="flex items-center gap-2.5 font-semibold">
          <Logo className="size-6" />
          DMDEGPT
        </Link>
        <IconButton label="Close sidebar" onClick={onCollapse}>
          <PanelLeft className="size-4.5" />
        </IconButton>
      </div>
      <nav aria-label="Main" className="px-2 pb-3">
        {can("chat.use") && (
          <Link to="/" className={cn(link, "font-medium")}>
            <SquarePen className="text-accent size-4.5" aria-hidden />
            New chat
          </Link>
        )}
        {!!waiting && (
          <NavLink to="/approvals" className={({ isActive }) => cn(link, "font-medium", isActive && "bg-hover")}>
            <BellRing className="text-warning size-4.5" aria-hidden />
            Waiting for you
            <span className="bg-warning-soft text-warning ml-auto rounded-full px-2 text-xs leading-5 tabular-nums">{waiting}</span>
          </NavLink>
        )}
        {can("projects.read") && (
          <NavLink to="/projects" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
            <FolderKanban className="size-4.5" aria-hidden />
            Projects
          </NavLink>
        )}
        {can("knowledge.read") && (
          <NavLink to="/knowledge" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
            <BookOpen className="size-4.5" aria-hidden />
            Knowledge
          </NavLink>
        )}
        {can("artifacts.read") && (
          <>
            <NavLink to="/artifacts" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
              <Shapes className="size-4.5" aria-hidden />
              Artifacts
            </NavLink>
            <NavLink to="/learning" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
              <GraduationCap className="size-4.5" aria-hidden />
              Learning
            </NavLink>
          </>
        )}
        {can("agents.use") && can("knowledge.read") && (
          <NavLink to="/research" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
            <Microscope className="size-4.5" aria-hidden />
            Research
          </NavLink>
        )}
        {can("agents.use") && can("skills.use") && (
          <NavLink
            to="/skills"
            className={({ isActive }) => cn(link, (isActive || pathname.startsWith("/workflows")) && "bg-hover font-medium")}
          >
            <Sparkles className="size-4.5" aria-hidden />
            Skills and workflows
          </NavLink>
        )}
        {can("chat.read") && (
          <NavLink to="/notes" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
            <NotebookPen className="size-4.5" aria-hidden />
            Notes
          </NavLink>
        )}
        {adminPage && (
          <NavLink to="/admin" className={({ isActive }) => cn(link, isActive && "bg-hover font-medium")}>
            <ShieldCheck className="size-4.5" aria-hidden />
            Administration
          </NavLink>
        )}
        <label className={cn(link, "focus-within:bg-hover")}>
          <Search className="size-4.5 shrink-0" aria-hidden />
          <input
            type="search"
            aria-label="Search chats"
            placeholder="Search chats"
            className="placeholder:text-ink w-full bg-transparent outline-none"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto px-2">
        <ConversationList search={search} />
      </div>
      <UserMenu />
    </div>
  );
}

function UserMenu() {
  const me = useMe();
  const signOut = useSignOut();
  const navigate = useNavigate();
  const [theme, setTheme] = useTheme();
  return (
    <div className="border-t p-2">
      <Menu
        side="top"
        align="start"
        className="w-60"
        trigger={
          <Button variant="ghost" className="text-ink h-auto w-full justify-start px-2.5 py-2 text-left">
            <span
              aria-hidden
              className="bg-accent-soft grid size-8 shrink-0 place-items-center rounded-full font-semibold uppercase"
            >
              {me.display_name.charAt(0)}
            </span>
            <span className="min-w-0">
              <span className="block truncate">{me.display_name}</span>
              <span className="text-muted block truncate text-xs font-normal">{me.roles.join(", ")}</span>
            </span>
          </Button>
        }
      >
        <MenuItem icon={<Settings className="size-4" />} onSelect={() => navigate("/settings")}>
          Settings
        </MenuItem>
        <MenuSeparator />
        <MenuChoices
          label="Appearance"
          value={theme}
          onChange={(value) => setTheme(value as Theme)}
          choices={[
            { value: "system", label: "Same as this device" },
            { value: "light", label: "Light" },
            { value: "dark", label: "Dark" },
          ]}
        />
        <MenuSeparator />
        <MenuItem icon={<LogOut className="size-4" />} onSelect={signOut}>
          Sign out
        </MenuItem>
      </Menu>
    </div>
  );
}
