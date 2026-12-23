import type { LucideIcon } from "lucide-react";

import type { Artifact } from "./queries";

/** What every editor gets. It keeps its own state, and tells when there is something to save. */
export interface EditorProps<Content> {
  artifact: Artifact;
  content: Content;
  canEdit: boolean;
  onChange: (read: () => Content) => void;
  /** Files that only the browser can make. */
  onDownloads: (downloads: Download[]) => void;
}

export interface Download {
  label: string;
  Icon?: LucideIcon;
  run: () => Promise<void> | void;
}
