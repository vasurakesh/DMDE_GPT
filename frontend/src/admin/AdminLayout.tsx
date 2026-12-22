import { Navigate, Outlet, useLocation } from "react-router";

import { useCan } from "@/auth/session";
import { Empty } from "@/ui/State";
import { Tabs } from "@/ui/Tabs";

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
      <Tabs label="Administration" tabs={allowed.map(({ path, label }) => ({ to: path, label }))} />
      {current && !can(current.permission) ? <Empty title="Your account cannot open this page." /> : <Outlet />}
    </div>
  );
}
