import { FilePenLine } from "lucide-react";
import { useEffect } from "react";
import { useNavigate } from "react-router";

import { upload } from "@/api/upload";
import type { Citation } from "@/chat/Citations";
import { IconButton } from "@/ui/IconButton";
import { useToast } from "@/ui/Toast";

import { type Job, useJob, useRefreshArtifacts } from "./queries";

interface Props {
  title: string;
  text: string;
  citations: Citation[];
  project: string | null;
}

/** Turns an answer into a document that can be edited and downloaded. */
export function OpenAsDocument({ title, text, citations, project }: Props) {
  const navigate = useNavigate();
  const refresh = useRefreshArtifacts();
  const toast = useToast();
  const work = useJob((job: Job) => {
    refresh();
    navigate(`/artifacts/${job.result!.artifact}`);
  });
  useEffect(() => {
    if (work.error) toast(work.error, true);
  }, [work.error, toast]);
  const open = () => {
    // The document has no links to passages, so what the numbers mean is written below the text.
    const sources = citations.filter((one) => one.is_available).map((one) => `${one.number}. ${one.title}${one.page ? `, page ${one.page}` : ""}`);
    const markdown = sources.length ? `${text}\n\n## Sources\n\n${sources.join("\n")}` : text;
    const name = `${(title || "Answer").replace(/[\\/:*?"<>|]/g, " ").slice(0, 150).trim()}.md`;
    const file = new File([markdown], name, { type: "text/markdown" });
    void work.start(() => upload<Job>("artifacts/import", file, () => undefined, project ? { project } : {}));
  };
  return (
    <IconButton label="Open as a document" busy={work.busy} onClick={open}>
      {!work.busy && <FilePenLine className="size-4" />}
    </IconButton>
  );
}
