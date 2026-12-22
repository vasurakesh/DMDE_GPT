import { CircleAlert, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

import { errorText } from "@/api/client";

import { Button } from "./Button";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="text-muted flex items-center justify-center gap-2 p-10">
      <LoaderCircle className="size-4 animate-spin" aria-hidden />
      {label}
    </div>
  );
}

export function LoadError({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 p-10 text-center">
      <CircleAlert className="text-danger size-5" aria-hidden />
      <p>{errorText(error)}</p>
      {onRetry && <Button onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="p-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="text-muted mt-1">{children}</div>}
    </div>
  );
}

interface QueryLike<T> {
  data: T | undefined;
  error: unknown;
  refetch: () => unknown;
}

/** Loading, error and content for one query. */
export function QueryState<T>({ query, children }: { query: QueryLike<T>; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return children(query.data);
  if (query.error) return <LoadError error={query.error} onRetry={() => query.refetch()} />;
  return <Loading />;
}

export function Notice({ tone, children }: { tone: "danger" | "warning"; children: ReactNode }) {
  const color = tone === "danger" ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning";
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={`rounded-lg px-3 py-2 ${color}`}>
      {children}
    </div>
  );
}
