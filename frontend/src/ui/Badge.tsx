import { CircleAlert, CircleCheck, CircleMinus } from "lucide-react";
import type { ReactNode } from "react";

const TONES = {
  good: { color: "text-accent", Icon: CircleCheck },
  bad: { color: "text-danger", Icon: CircleAlert },
  off: { color: "text-muted", Icon: CircleMinus },
};

/** A state with an icon and a word, so that it never depends on color alone. */
export function Badge({ tone, children }: { tone: keyof typeof TONES; children: ReactNode }) {
  const { color, Icon } = TONES[tone];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Icon className={`size-4 ${color}`} aria-hidden />
      {children}
    </span>
  );
}
