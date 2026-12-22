import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export type Library = Schema["Library"];
export type Document = Schema["Document"];
export type DocumentDetail = Schema["DocumentDetail"];
export type Version = Schema["Version"];
export type Chunk = Schema["Chunk"];
export type Grant = Schema["Grant"];
export type Level = Schema["AccessLevelEnum"];
type DocumentPage = Schema["PaginatedDocumentList"];

export const isBusy = (version: Version) => version.status === "queued" || version.status === "processing";

const KEY = "knowledge";
const POLL = 2_000;

/** Those of one project: its notebooks and the libraries connected to it. Or all of them. */
export const useLibraries = (project?: string | null) =>
  useQuery({
    queryKey: [KEY, "libraries", project ?? null],
    queryFn: () => api<Library[]>(`knowledge/libraries${project ? `?project=${project}` : ""}`),
  });

export const useLibrary = (id: string) =>
  useQuery({ queryKey: [KEY, "library", id], queryFn: () => api<Library>(`knowledge/libraries/${id}`) });

interface DocumentFilter {
  library?: string;
  project?: string | null;
  search?: string;
  tag?: string;
  ready?: boolean;
  page?: number;
}

export function useDocuments({ library, project, search = "", tag = "", ready, page = 1 }: DocumentFilter) {
  const params = new URLSearchParams({ search, tag, page: String(page) });
  if (ready) params.set("ready", "true");
  if (project) params.set("project", project);
  const path = library ? `knowledge/libraries/${library}/documents` : "knowledge/documents";
  return useQuery({
    queryKey: [KEY, "documents", path, params.toString()],
    queryFn: () => api<DocumentPage>(`${path}?${params}`),
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) => (state.data?.results.some((d) => isBusy(d.latest)) ? POLL : false),
  });
}

const documentQuery = (id: string) => ({
  queryKey: [KEY, "document", id],
  queryFn: () => api<DocumentDetail>(`knowledge/documents/${id}`),
  refetchInterval: ({ state }: { state: { data?: DocumentDetail } }) =>
    state.data && isBusy(state.data.latest) ? POLL : (false as const),
});

export const useDocument = (id: string) => useQuery(documentQuery(id));

export const useDocumentList = (ids: string[]) => useQueries({ queries: ids.map(documentQuery) });

export const useChunk = (id: string | null | undefined) =>
  useQuery({
    queryKey: [KEY, "chunk", id],
    queryFn: () => api<Chunk>(`knowledge/chunks/${id}`),
    enabled: !!id,
  });

export const useSections = (version: string, page: number, around: number) =>
  useQuery({
    queryKey: [KEY, "sections", version, page, around],
    queryFn: () =>
      api<Schema["PaginatedSectionList"]>(`knowledge/versions/${version}/sections?page=${page}&around=${around}`),
    placeholderData: keepPreviousData,
  });

export const useChanges = (version: string, since: string | null) =>
  useQuery({
    queryKey: [KEY, "changes", version, since],
    queryFn: () => api<Schema["Change"][]>(`knowledge/versions/${version}/changes?since=${since}`),
    enabled: !!since,
  });

export const useSearch = (query: string, library: string) =>
  useQuery({
    queryKey: [KEY, "search", query, library],
    queryFn: () =>
      api<Schema["SearchHit"][]>("knowledge/search", "POST", {
        query,
        libraries: library ? [library] : [],
        limit: 20,
      }),
    enabled: query !== "",
    staleTime: 60_000,
  });

export const useAccess = <T>(path: string) =>
  useQuery({ queryKey: [KEY, "access", path], queryFn: () => api<T>(`knowledge/${path}`) });

export const usePrincipals = (search: string) =>
  useQuery({
    queryKey: [KEY, "principals", search],
    queryFn: () => api<Schema["Principal"][]>(`knowledge/principals?${new URLSearchParams({ search })}`),
    enabled: search !== "",
    placeholderData: keepPreviousData,
  });

interface Change {
  path: string;
  method: "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
}

export function useRefreshKnowledge() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: [KEY] });
}

/** Any change of libraries and documents. Everything shown about them is loaded again. */
export function useChangeKnowledge<T = unknown>() {
  const refresh = useRefreshKnowledge();
  return useMutation({
    mutationFn: ({ path, method, body }: Change) => api<T>(`knowledge/${path}`, method, body),
    onSuccess: (_, { method }) => {
      // The page of something deleted closes first. Loading it again would only show an error.
      if (method !== "DELETE") refresh();
      else setTimeout(refresh, 0);
    },
  });
}
