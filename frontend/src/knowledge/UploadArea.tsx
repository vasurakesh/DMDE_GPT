import { CloudUpload, X } from "lucide-react";
import { type DragEvent, type ReactNode, type Ref, useRef, useState } from "react";

import { errorText } from "@/api/client";
import { upload } from "@/api/upload";
import { Button } from "@/ui/Button";
import { IconButton } from "@/ui/IconButton";

import { useRefreshKnowledge } from "./queries";

export const ACCEPT =
  ".pdf,.doc,.docx,.odt,.rtf,.ppt,.pptx,.odp,.xls,.xlsx,.ods,.txt,.log,.md,.markdown,.csv,.tsv,.html,.htm,.xhtml,.epub,.png,.jpg,.jpeg,.tif,.tiff";
const PARALLEL = 3;

interface Item {
  id: number;
  name: string;
  percent: number;
  error?: string;
}

/** Files that are being sent to `path`, a few at a time. Finished ones leave the list. */
export function useUploads(path: string) {
  const refresh = useRefreshKnowledge();
  const [items, setItems] = useState<Item[]>([]);
  const change = (id: number, values: Partial<Item>) =>
    setItems((old) => old.map((item) => (item.id === id ? { ...item, ...values } : item)));
  const remove = (id: number) => setItems((old) => old.filter((item) => item.id !== id));
  const add = async (files: Iterable<File>) => {
    const waiting = [...files].map((file) => ({ file, id: Math.random() }));
    setItems((old) => [...old, ...waiting.map(({ file, id }) => ({ id, name: file.name, percent: 0 }))]);
    const work = async () => {
      for (let next = waiting.shift(); next; next = waiting.shift()) {
        const { id, file } = next;
        try {
          await upload(path, file, (percent) => change(id, { percent }));
          remove(id);
          refresh();
        } catch (error) {
          change(id, { error: errorText(error) });
        }
      }
    };
    await Promise.all(Array.from({ length: PARALLEL }, work));
  };
  return { items, add, remove };
}

interface Props {
  uploads: ReturnType<typeof useUploads>;
  children: ReactNode;
}

/** Everything inside accepts files that are dropped on it. */
export function UploadArea({ uploads, children }: Props) {
  const [over, setOver] = useState(false);
  const depth = useRef(0);
  const isFile = (event: DragEvent) => event.dataTransfer.types.includes("Files");
  return (
    <div
      className="relative min-h-60"
      onDragEnter={(event) => {
        if (!isFile(event)) return;
        depth.current += 1;
        setOver(true);
      }}
      onDragLeave={(event) => {
        if (!isFile(event)) return;
        depth.current -= 1;
        if (depth.current === 0) setOver(false);
      }}
      onDragOver={(event) => isFile(event) && event.preventDefault()}
      onDrop={(event) => {
        event.preventDefault();
        depth.current = 0;
        setOver(false);
        uploads.add(event.dataTransfer.files);
      }}
    >
      {over && (
        <div className="bg-accent-soft/90 border-accent pointer-events-none absolute inset-0 z-10 grid place-items-center rounded-xl border-2 border-dashed font-medium">
          Drop the files to add them
        </div>
      )}
      {uploads.items.length > 0 && (
        <ul aria-label="Uploads" className="mb-3 divide-y rounded-xl border">
          {uploads.items.map((item) => (
            <li key={item.id} className="flex items-center gap-3 px-3 py-2">
              <span className="min-w-0 flex-1 truncate">{item.name}</span>
              {item.error ? (
                <>
                  <span role="alert" className="text-danger">
                    {item.error}
                  </span>
                  <IconButton label={`Dismiss ${item.name}`} onClick={() => uploads.remove(item.id)}>
                    <X className="size-4" />
                  </IconButton>
                </>
              ) : (
                <span className="text-muted tabular-nums">{item.percent < 100 ? `${item.percent}%` : "Storing"}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {children}
    </div>
  );
}

interface ButtonProps {
  label: string;
  multiple?: boolean;
  variant?: "primary" | "secondary";
  onFiles: (files: File[]) => void;
}

export function UploadButton({ label, multiple, variant, onFiles }: ButtonProps) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button variant={variant} onClick={() => input.current?.click()}>
        <CloudUpload className="size-4" aria-hidden />
        {label}
      </Button>
      <FileInput ref={input} label={label} multiple={multiple} onFiles={onFiles} />
    </>
  );
}

export function FileInput({
  ref,
  label,
  multiple,
  onFiles,
}: Omit<ButtonProps, "variant"> & { ref: Ref<HTMLInputElement> }) {
  return (
    <input
      ref={ref}
      type="file"
      hidden
      aria-label={label}
      accept={ACCEPT}
      multiple={multiple}
      onChange={(event) => {
        const files = [...(event.target.files ?? [])];
        event.target.value = ""; // The same file can then be chosen again.
        if (files.length) onFiles(files);
      }}
    />
  );
}
