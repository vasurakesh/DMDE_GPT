import { DropdownMenu } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "./cn";
import { Menu, MenuItem } from "./Menu";
import { Tip } from "./Tip";

interface Props {
  label: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}

/** A button of an editor's toolbar. It leaves the selection in the editor alone. */
export function ToolButton({ label, active, disabled, onClick, children }: Props) {
  return (
    <Tip label={label}>
      <button
        type="button"
        aria-label={label}
        aria-pressed={active}
        disabled={disabled}
        className={cn(
          "hover:bg-hover inline-flex h-8 min-w-8 shrink-0 items-center justify-center gap-1.5 rounded-md px-1.5 disabled:opacity-40",
          active && "bg-accent-soft hover:bg-accent-soft",
        )}
        onMouseDown={(event) => event.preventDefault()}
        onClick={onClick}
      >
        {children}
      </button>
    </Tip>
  );
}

export const ToolGap = () => <span aria-hidden className="bg-line mx-1 h-5 w-px shrink-0" />;

export function Toolbar({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="toolbar" aria-label={label} className="flex flex-wrap items-center gap-0.5 border-b px-2 py-1">
      {children}
    </div>
  );
}

interface ColorProps {
  label: string;
  value: string | null | undefined;
  /** Colours by name, before the free choice. */
  choices: { value: string; label: string; shown: string }[];
  none?: string;
  onChange: (value: string | null) => void;
  children: ReactNode;
}

/** A small palette with a free choice at its end. */
export function ColorChoice({ label, value, choices, none, onChange, children }: ColorProps) {
  return (
    <Menu
      align="start"
      returnFocus={false}
      className="p-2"
      trigger={
        <button
          type="button"
          aria-label={label}
          title={label}
          className="hover:bg-hover inline-flex h-8 min-w-8 flex-col items-center justify-center rounded-md px-1.5"
        >
          {children}
          <span
            aria-hidden
            className="mt-0.5 h-1 w-4 rounded-full border"
            style={{ background: choices.find((c) => c.value === value)?.shown ?? value ?? "transparent" }}
          />
        </button>
      }
    >
      <div className="grid w-44 grid-cols-6 gap-1.5">
        {choices.map((choice) => (
          <DropdownMenu.Item
            key={choice.value}
            aria-label={choice.label}
            title={choice.label}
            className="data-highlighted:outline-accent size-6 cursor-pointer rounded border data-highlighted:outline-2"
            style={{ background: choice.shown }}
            onSelect={() => onChange(choice.value)}
          />
        ))}
      </div>
      <label className="hover:bg-hover mt-2 flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-[13px]">
        <input
          type="color"
          className="size-6 cursor-pointer"
          value={/^#[0-9a-f]{6}$/i.test(value ?? "") ? value! : "#0f766e"}
          onChange={(e) => onChange(e.target.value)}
        />
        Another colour
      </label>
      {none && <MenuItem onSelect={() => onChange(null)}>{none}</MenuItem>}
    </Menu>
  );
}
