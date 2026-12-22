import { useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router";

import { cn } from "./cn";

/** Pages that belong together. Each has an address of its own. */
export function Tabs({ label, tabs }: { label: string; tabs: { to: string; label: string; end?: boolean }[] }) {
  const nav = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  useEffect(() => {
    // On a phone the open page can be beyond the edge.
    const current = nav.current?.querySelector<HTMLElement>("[aria-current]");
    if (nav.current && current) nav.current.scrollLeft = current.offsetLeft - nav.current.offsetLeft - 48;
  }, [pathname]);
  return (
    <nav ref={nav} aria-label={label} className="mb-6 flex gap-1 overflow-x-auto border-b">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end={tab.end}
          className={({ isActive }) =>
            cn(
              "text-muted hover:text-ink -mb-px border-b-2 border-transparent px-3 py-2 whitespace-nowrap",
              isActive && "border-accent text-ink font-medium",
            )
          }
        >
          {tab.label}
        </NavLink>
      ))}
    </nav>
  );
}
