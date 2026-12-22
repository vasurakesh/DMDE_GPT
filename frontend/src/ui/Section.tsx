import type { ReactNode } from "react";

/** One part of a settings page: what it is on the left, the form on the right. */
export function Section({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="grid gap-4 border-t py-7 md:grid-cols-[14rem_1fr] md:gap-8">
      <div>
        <h2 className="font-semibold">{title}</h2>
        <p className="text-muted mt-1">{text}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}
