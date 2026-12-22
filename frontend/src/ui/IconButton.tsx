import type { ComponentProps } from "react";

import { Button } from "./Button";
import { Tip } from "./Tip";

type Props = Omit<ComponentProps<typeof Button>, "size"> & { label: string };

/** An icon-only button. The label is its tooltip and its accessible name. */
export function IconButton({ label, variant = "ghost", ...rest }: Props) {
  return (
    <Tip label={label}>
      <Button size="icon" variant={variant} aria-label={label} {...rest} />
    </Tip>
  );
}
