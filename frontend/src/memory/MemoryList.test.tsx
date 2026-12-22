import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { Tooltip } from "radix-ui";
import { MemoryRouter } from "react-router";

import { ToastProvider } from "@/ui/Toast";

import { MemoryList } from "./MemoryList";

const memory = { id: "m", text: "Petra is the site manager.", kind: "fact", is_enabled: true, created_at: "2026-12-22T10:00:00Z" };

afterEach(() => vi.unstubAllGlobals());

test("a switch that the server refuses moves back and says why", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["session"], { user: { permissions: ["chat.use"] } });
  let refuse = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn((_: string, options?: RequestInit) => {
      const reply = (status: number, body: unknown) =>
        new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
      if (options?.method !== "PATCH") return Promise.resolve(reply(200, [memory]));
      return new Promise((resolve) => (refuse = () => resolve(reply(403, { detail: "Not allowed." }))));
    }),
  );
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter>
          <Tooltip.Provider>
            <MemoryList place={{ scope: "user" }} canEdit />
          </Tooltip.Provider>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
  const control = await screen.findByRole("switch");
  control.click();
  await waitFor(() => expect(control).not.toBeChecked());
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ method: "PATCH" })));
  refuse();
  await waitFor(() => expect(control).toBeChecked());
  expect(screen.getAllByText("Not allowed.").length).toBeGreaterThan(0);
});
