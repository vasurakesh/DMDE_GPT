import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";

import type { Box, Theme } from "./model";

export interface Layout {
  id: string;
  name: string;
  background?: string;
  boxes: Box[];
}

/** Themes and layouts. The server has the only list, because it also makes slides. */
export const useSlideOptions = () =>
  useQuery({
    queryKey: ["slide-options"],
    queryFn: () => api<{ themes: Theme[]; layouts: Layout[] }>("artifacts/slide-options"),
    staleTime: Infinity,
  });
