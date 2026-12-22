import { Navigate, NavLink, Outlet, useLocation } from "react-router";

import { useCan } from "@/auth/session";
import { cn } from "@/ui/cn";
import { Empty } from "@/ui/State";

import { adminPages } from "./pages";

export function AdminLayout() {
  const can = useCan();
  const { pathname } = useLocation();
  const allowed = adminPages.filter((page) => can(page.permission));
  const first = allowed[0];
  if (!first) return <Empty title="Your account has no access to the administration." />;
  if (pathname === "/admin") return <Navigate to={first.path} replace />;
  const current = adminPages.find((page) => pathname === `/admin/${page.path}`);
  return (
    <div className="mx-auto max-w-6xl px-4 py-6">
      <h1 className="mb-4 text-xl font-semibold">Administration</h1>
      <nav aria-label="Administration" className="mb-6 flex gap-1 overflow-x-auto border-b">
        {allowed.map((page) => (
          <NavLink
            key={page.path}
            to={page.path}
            className={({ isActive }) =>
              cn(
                "text-muted hover:text-ink -mb-px border-b-2 border-transparent px-3 py-2 whitespace-nowrap",
                isActive && "border-accent text-ink font-medium",
              )
            }
          >
            {page.label}
          </NavLink>
        ))}
      </nav>
      {current && !can(current.permission) ? <Empty title="Your account cannot open this page." /> : <Outlet />}
    </div>
  );
}
