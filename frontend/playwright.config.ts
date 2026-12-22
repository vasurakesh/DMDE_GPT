import { defineConfig, devices } from "@playwright/test";

// Runs against an installed system. See docs/developer-guide.md.
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 30_000 }, // A small model on a processor needs a while.
  use: {
    actionTimeout: 30_000,
    ...devices["Desktop Chrome"],
    baseURL: process.env.E2E_URL ?? "https://localhost",
    ignoreHTTPSErrors: true, // The certificate comes from the installation's own authority.
    screenshot: "only-on-failure",
  },
});
