import { LoaderCircle } from "lucide-react";
import type { ComponentProps } from "react";

import { cn } from "./cn";

const VARIANTS = {
  primary: "bg-accent text-accent-ink hover:opacity-90",
  secondary: "border bg-raised hover:bg-hover",
  ghost: "text-muted hover:bg-hover hover:text-ink",
  danger: "bg-danger text-white dark:text-black hover:opacity-90",
};

interface Props extends ComponentProps<"button"> {
  variant?: keyof typeof VARIANTS;
  size?: "md" | "sm" | "icon";
  busy?: boolean;
}

export function Button({ variant = "secondary", size = "md", busy, className, children, disabled, ...rest }: Props) {
  return (
    <button
      type="button"
      disabled={disabled || busy}
      className={cn(
        "inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition-colors disabled:pointer-events-none disabled:opacity-50",
        { md: "h-9 px-3.5", sm: "h-8 px-2.5 text-[13px]", icon: "size-8" }[size],
        VARIANTS[variant],
        className,
      )}
      {...rest}
    >
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
