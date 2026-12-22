import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";

import { EVERYTHING, useSourceChoice } from "./sources";

const documents: Record<string, object> = {
  a: { id: "a", title: "Lease", current_version: "v", latest: { status: "ready", job: {} } },
  b: { id: "b", title: "Scan", current_version: null, latest: { status: "queued", job: { status: "queued" } } },
};

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["session"], { user: { permissions: ["knowledge.read", "knowledge.use"] } });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      const found = path.endsWith("/libraries") ? [] : documents[path.split("/").at(-1)!];
      return new Response(JSON.stringify(found ?? {}), {
        status: found ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
  return renderHook(() => useSourceChoice(), { wrapper }).result;
}

afterEach(() => vi.unstubAllGlobals());

test("a question waits until every chosen document can be read", async () => {
  const choice = show();
  expect(choice.current.isReady).toBe(true);
  act(() => choice.current.set({ ...EVERYTHING, documents: ["a"] }));
  await waitFor(() => expect(choice.current.isReady).toBe(true));
  act(() => choice.current.set({ ...EVERYTHING, documents: ["a", "b"] }));
  await waitFor(() => expect(choice.current.chips[1]?.name).toBe("Scan"));
  expect(choice.current.isReady).toBe(false);
});

test("removing the last source does not turn into searching everything", () => {
  const choice = show();
  act(() => choice.current.set({ ...EVERYTHING, documents: ["a"] }));
  act(() => choice.current.remove("a"));
  expect(choice.current.value).toBeNull();
});

test("comparing needs two documents", () => {
  const choice = show();
  act(() => choice.current.set({ ...EVERYTHING, documents: ["a", "b"] }));
  act(() => choice.current.setMode("compare"));
  expect(choice.current.mode).toBe("compare");
  act(() => choice.current.remove("b"));
  expect(choice.current.mode).toBe("ask");
});

test("a source that is gone blocks the question instead of being ignored", async () => {
  const choice = show();
  act(() => choice.current.set({ ...EVERYTHING, documents: ["gone"] }));
  await waitFor(() => expect(choice.current.chips[0]?.name).toBe("No longer available"));
  expect(choice.current.isReady).toBe(false);
});
