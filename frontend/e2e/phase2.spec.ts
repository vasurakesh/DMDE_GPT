import path from "node:path";

import { expect, type Page } from "@playwright/test";

import { ADMIN, ADMIN_PASSWORD, chooseReasoning, createPerson, finishedAnswer, send, signIn, test } from "./helpers";

const DOCUMENTS = path.join(import.meta.dirname, "../../evaluation/documents");
const file = (name: string) => path.join(DOCUMENTS, name);

const row = (page: Page, title: string) => page.getByRole("row", { name: new RegExp(title) });

async function search(page: Page, text: string) {
  await page.goto(`/knowledge/search?${new URLSearchParams({ q: text })}`);
  // Wait for the outcome, or a check that something is absent would pass while the search runs.
  const outcome = page.getByText("Nothing fits this search").or(page.locator("main ol > li"));
  await expect(outcome.first()).toBeVisible({ timeout: 90_000 });
}

test("documents are found, cited, compared, and closed to people without access", async ({
  page: admin,
  browser,
  problems,
}) => {
  test.setTimeout(400_000);
  await signIn(admin, ADMIN, ADMIN_PASSWORD);
  await expect(admin.getByRole("link", { name: "Administration" })).toBeVisible();
  const ana = await createPerson(admin, browser, problems, "Ana");
  const benName = `Ben${Date.now().toString(36)}`;
  const ben = await createPerson(admin, browser, problems, benName);
  
  // Uploading: good files become ready, and bad ones say what is wrong with them.
  await ana.getByRole("link", { name: "Knowledge" }).click();
  await ana.getByRole("button", { name: "New library" }).click();
  const library = `Policies ${Date.now().toString(36)}`;
  await ana.getByLabel("Name").fill(library);
  await ana.getByRole("button", { name: "Create" }).click();
  await expect(ana.getByRole("heading", { name: library })).toBeVisible();
  const libraryUrl = ana.url();
  await ana.getByLabel("Add files").setInputFiles([
    file("travel-policy.pdf"),
    file("lease-v1.pdf"),
    file("salaries.pdf"),
    file("supplier-notice.pdf"),
    path.join(import.meta.dirname, "files/protected.pdf"),
  ]);
  await ana.getByLabel("Add files").setInputFiles([
    { name: "damaged.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7\nthis is not a PDF") },
    { name: "program.docx", mimeType: "application/octet-stream", buffer: Buffer.from("MZ\x90\x00 not a document") },
  ]);
  await expect(row(ana, "travel-policy").getByText("Ready")).toBeVisible({ timeout: 180_000 });
  await expect(row(ana, "supplier-notice").getByText("Ready")).toBeVisible({ timeout: 90_000 });
  await expect(row(ana, "protected").getByText(/protected with a password/)).toBeVisible({ timeout: 90_000 });
  await expect(row(ana, "damaged").getByText("Failed")).toBeVisible({ timeout: 90_000 });
  await expect(ana.getByText(/not supported|does not match/).first()).toBeVisible();

  // Nobody else sees any of it, until the library is shared.
  await search(ben, "Bluefinch");
  await expect(ben.getByText("Nothing fits this search")).toBeVisible();
  await ana.getByRole("button", { name: "Share" }).click();
  await ana.getByLabel("Add people or groups").fill(benName);
  await ana.getByRole("list", { name: "Matches" }).getByRole("button", { name: benName }).click();
  await ana.getByRole("button", { name: "Save" }).click();
  await expect(ana.getByRole("dialog")).toHaveCount(0);

  await search(ben, "Bluefinch");
  await expect(ben.getByRole("link", { name: /salaries/ }).first()).toBeVisible();
  await ben.getByRole("link", { name: /salaries/ }).first().click();
  await expect(ben.getByRole("heading", { name: "salaries" })).toBeVisible();
  const salariesUrl = ben.url();

  // One document in the shared library is closed to all but its managers.
  await ana.getByRole("link", { name: "salaries" }).click();
  await ana.getByRole("button", { name: "More" }).click();
  await ana.getByRole("menuitem", { name: "Who can open it" }).click();
  await ana.getByLabel(/Only the library's managers/).check();
  await ana.getByRole("button", { name: "Save" }).click();
  await expect(ana.getByRole("dialog")).toHaveCount(0);
  await ben.goto(salariesUrl);
  await expect(ben.getByRole("heading", { name: "salaries" })).toHaveCount(0);
  await expect(ben.getByRole("alert")).toBeVisible();
  await search(ben, "Bluefinch salary of the chief executive");
  await expect(ben.getByText(/412,000|codeword/)).toHaveCount(0);

  // A result opens the page that it comes from, with the passage marked.
  await search(ben, "hotel limit in Switzerland");
  await ben.getByRole("link", { name: /travel-policy/ }).first().click();
  await expect(ben.getByRole("spinbutton")).toHaveValue("2");
  await expect(ben.getByRole("img", { name: /Page 2/ })).toBeVisible();

  // An answer from documents names its sources, and a source opens at the right page.
  await ben.goto("/");
  await chooseReasoning(ben, "Fast");
  await ben.getByRole("button", { name: /Sources|Documents/ }).first().click();
  await ben.getByLabel("All documents").check();
  await ben.getByRole("button", { name: "Use this" }).click();
  await send(ben, "What is the hotel limit per night in Switzerland?");
  await ben.waitForURL(/\/c\//);
  const answer = await finishedAnswer(ben);
  const source = answer.getByRole("region", { name: "Sources of this answer" }).getByRole("button", { name: /travel-policy/ });
  await source.first().click();
  const panel = ben.getByRole("complementary", { name: "Source" });
  await expect(panel.getByRole("heading", { name: "travel-policy" })).toBeVisible();
  await expect(panel.getByRole("img", { name: /Page 2/ })).toBeVisible();
  await panel.getByRole("button", { name: "Close source" }).click();

  // A second version shows what changed.
  await ana.goto(libraryUrl);
  await ana.getByRole("link", { name: "lease-v1" }).click();
  await ana.getByLabel("New version").setInputFiles(file("lease-v2.pdf"));
  await ana.getByRole("tab", { name: "Versions (2)" }).click({ timeout: 60_000 });
  await ana.getByRole("button", { name: "What changed since version 1" }).first().click({ timeout: 120_000 });
  const changes = ana.getByRole("region", { name: "Changes" });
  await expect(changes.getByText(/8,400/)).toBeVisible();
  await expect(changes.getByText(/8,950/)).toBeVisible();

  // Taking the access away also closes the sources of answers that exist.
  await ana.goto(libraryUrl);
  await ana.getByRole("button", { name: "Share" }).click();
  await ana.getByRole("button", { name: `Remove ${benName}` }).click();
  await ana.getByRole("button", { name: "Save" }).click();
  await expect(ana.getByRole("dialog")).toHaveCount(0);
  await ben.reload();
  await expect(ben.getByText("No longer available to you").first()).toBeVisible();
  await search(ben, "hotel limit in Switzerland");
  await expect(ben.getByText("Nothing fits this search")).toBeVisible();
});
