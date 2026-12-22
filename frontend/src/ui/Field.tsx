import { type ComponentProps, type ReactNode, useId } from "react";

import { cn } from "./cn";

export const inputClass =
  "w-full rounded-lg border bg-raised px-3 py-2 placeholder:text-muted/70 disabled:opacity-60 aria-invalid:border-danger";

interface FieldProps {
  label: string;
  hint?: string;
  error?: string;
  children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: true }) => ReactNode;
}

export function Field({ label, hint, error, children }: FieldProps) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-medium">
        {label}
      </label>
      {children({
        id,
        "aria-describedby": note ? `${id}-note` : undefined,
        "aria-invalid": error ? true : undefined,
      })}
      {note && (
        <p id={`${id}-note`} className={cn("mt-1.5 text-[13px]", error ? "text-danger" : "text-muted")}>
          {note}
        </p>
      )}
    </div>
  );
}

type InputFieldProps = ComponentProps<"input"> & { label: string; hint?: string; error?: string };

export function InputField({ label, hint, error, ...input }: InputFieldProps) {
  return (
    <Field label={label} hint={hint} error={error}>
      {(props) => <input className={inputClass} {...props} {...input} />}
    </Field>
  );
}

type SelectFieldProps = ComponentProps<"select"> & { label: string; hint?: string; error?: string };

export function SelectField({ label, hint, error, ...select }: SelectFieldProps) {
  return (
    <Field label={label} hint={hint} error={error}>
      {(props) => <select className={cn(inputClass, "h-9.5")} {...props} {...select} />}
    </Field>
  );
}
