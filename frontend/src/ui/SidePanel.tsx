import { X } from "lucide-react";
import type { ReactNode } from "react";

import { IconButton } from "./IconButton";

interface Props {
  title: string;
  onClose: () => void;
  /** Stays in place above the part that scrolls. */
  top?: ReactNode;
  children: ReactNode;
}

/** A panel at the right of an editor. On a small screen it lies over the editor. */
export function SidePanel({ title, onClose, top, children }: Props) {
  return (
    <aside
      aria-label={title}
      className="bg-panel flex h-full w-80 shrink-0 flex-col border-l max-lg:absolute max-lg:inset-y-0 max-lg:right-0 max-lg:z-20 max-lg:max-w-full max-lg:shadow-xl"
    >
      <div className="flex items-center justify-between py-2 pr-2 pl-4">
        <h2 className="font-semibold">{title}</h2>
        <IconButton label="Close the panel" onClick={onClose}>
          <X className="size-4" />
        </IconButton>
      </div>
      {top}
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-4">{children}</div>
    </aside>
  );
}
