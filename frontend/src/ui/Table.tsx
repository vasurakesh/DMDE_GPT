import type { ReactNode } from "react";

export function Table({ label, headings, children }: { label: string; headings: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-xl border">
      <table aria-label={label} className="w-full text-left [&_td]:px-3 [&_td]:py-2.5 [&_tr+tr]:border-t">
        <thead className="bg-panel text-muted border-b text-[13px]">
          <tr>
            {headings.map((heading) => (
              <th key={heading} scope="col" className="px-3 py-2 font-medium whitespace-nowrap">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

interface PagerProps {
  page: number;
  data: { count: number; next?: string | null; previous?: string | null };
  onChange: (page: number) => void;
}

export function Pager({ page, data, onChange }: PagerProps) {
  if (!data.next && !data.previous) return null;
  const button = "rounded-lg border px-3 py-1.5 hover:bg-hover disabled:opacity-40";
  return (
    <nav aria-label="Pages" className="text-muted mt-3 flex items-center justify-end gap-3">
      <span>
        Page {page}, {data.count.toLocaleString()} in total
      </span>
      <button type="button" className={button} disabled={!data.previous} onClick={() => onChange(page - 1)}>
        Previous
      </button>
      <button type="button" className={button} disabled={!data.next} onClick={() => onChange(page + 1)}>
        Next
      </button>
    </nav>
  );
}
