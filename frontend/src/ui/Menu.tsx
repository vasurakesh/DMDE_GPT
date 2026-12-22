import { Check } from "lucide-react";
import { DropdownMenu } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "./cn";

const ITEM =
  "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 outline-none select-none data-highlighted:bg-hover data-disabled:opacity-50";

interface MenuProps {
  trigger: ReactNode;
  children: ReactNode;
  align?: "start" | "end";
  side?: "top" | "bottom";
  className?: string;
  /** False when a choice moves the focus somewhere else, such as into the text of an editor. */
  returnFocus?: boolean;
}

export function Menu({ trigger, children, align = "end", side = "bottom", className, returnFocus = true }: MenuProps) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>{trigger}</DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align={align}
          side={side}
          sideOffset={6}
          collisionPadding={8}
          onCloseAutoFocus={(event) => !returnFocus && event.preventDefault()}
          className={cn(
            "bg-raised z-50 max-h-(--radix-dropdown-menu-content-available-height) min-w-44 overflow-y-auto rounded-xl border p-1 shadow-lg",
            className,
          )}
        >
          {children}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

interface MenuItemProps {
  icon?: ReactNode;
  children: ReactNode;
  danger?: boolean;
  onSelect: () => void;
}

export function MenuItem({ icon, children, danger, onSelect }: MenuItemProps) {
  return (
    <DropdownMenu.Item onSelect={onSelect} className={cn(ITEM, danger && "text-danger")}>
      {icon}
      {children}
    </DropdownMenu.Item>
  );
}

interface Choice {
  value: string;
  label: string;
  description?: string;
}

interface MenuChoicesProps {
  label: string;
  value: string;
  choices: Choice[];
  onChange: (value: string) => void;
}

export function MenuChoices({ label, value, choices, onChange }: MenuChoicesProps) {
  return (
    <DropdownMenu.RadioGroup value={value} onValueChange={onChange} aria-label={label}>
      <DropdownMenu.Label className="text-muted px-2.5 pt-1.5 pb-1 text-xs font-medium">{label}</DropdownMenu.Label>
      {choices.map((choice) => (
        <DropdownMenu.RadioItem key={choice.value} value={choice.value} className={ITEM}>
          <span className="min-w-0 flex-1">
            <span className="block">{choice.label}</span>
            {choice.description && <span className="text-muted block text-xs">{choice.description}</span>}
          </span>
          <DropdownMenu.ItemIndicator>
            <Check className="text-accent size-4" />
          </DropdownMenu.ItemIndicator>
        </DropdownMenu.RadioItem>
      ))}
    </DropdownMenu.RadioGroup>
  );
}

export function MenuSeparator() {
  return <DropdownMenu.Separator className="bg-line my-1 h-px" />;
}
