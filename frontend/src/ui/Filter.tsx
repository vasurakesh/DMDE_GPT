import { cn } from "./cn";

interface Props<T extends string> {
  label: string;
  value: T;
  choices: { value: T; label: string }[];
  onChange: (value: T) => void;
}

/** A row of buttons, of which one is on. */
export function Filter<T extends string>({ label, value, choices, onChange }: Props<T>) {
  return (
    <div role="group" aria-label={label} className="flex gap-1 overflow-x-auto">
      {choices.map((choice) => (
        <button
          key={choice.value}
          type="button"
          aria-pressed={choice.value === value}
          className={cn("hover:bg-hover rounded-lg px-2.5 py-1 whitespace-nowrap", choice.value === value && "bg-hover font-medium")}
          onClick={() => onChange(choice.value)}
        >
          {choice.label}
        </button>
      ))}
    </div>
  );
}
