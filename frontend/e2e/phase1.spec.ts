import { expect } from "@playwright/test";

import { ADMIN, ADMIN_PASSWORD, chooseReasoning, createPerson, finishedAnswer, send, signIn, test } from "./helpers";

test("two people chat, stop, regenerate and reload, and cannot open each other's chats", async ({
  page: admin,
  browser,
  problems,
}) => {
  await signIn(admin, ADMIN, ADMIN_PASSWORD);
  await expect(admin.getByRole("link", { name: "Administration" })).toBeVisible();
  const ana = await createPerson(admin, browser, problems, "Ana");
  const ben = await createPerson(admin, browser, problems, "Ben");
  await expect(ana.getByRole("link", { name: "Administration" })).toHaveCount(0);

  // Both ask at the same time.
  await chooseReasoning(ana, "Fast");
  await chooseReasoning(ben, "Fast");
  await Promise.all([
    send(ana, "Reply with one short sentence about the sea."),
    send(ben, "Reply with one short sentence about mountains."),
  ]);
  await ana.waitForURL(/\/c\//);
  await ben.waitForURL(/\/c\//);
  const [first] = await Promise.all([finishedAnswer(ana), finishedAnswer(ben)]);
  const firstText = await first.locator(".answer").innerText();
  expect(firstText.length).toBeGreaterThan(5);

  // Regenerating keeps the first answer.
  await ana.getByRole("button", { name: /Answer again/ }).click();
  await expect(ana.getByText("2 / 2")).toBeVisible();
  await finishedAnswer(ana);
  await ana.getByRole("button", { name: "Earlier version" }).click();
  await expect(ana.getByText("1 / 2")).toBeVisible();
  await expect(ana.locator(".answer")).toHaveText(firstText, { useInnerText: true });

  await expect(ana.getByRole("button", { name: "Fast reasoning" })).toBeVisible();

  // Stopping keeps what was written.
  await send(ana, "Write a very long story about a lighthouse keeper, at least 2000 words.");
  await expect(ana.getByRole("article", { name: "Answer" })).toHaveCount(2);
  const story = ana.getByRole("article", { name: "Answer" }).last();
  await expect(story.locator(".answer")).toContainText(/\w+ \w+ \w+/);
  await ana.getByRole("button", { name: "Stop" }).click();
  await expect(ana.getByText("You stopped this answer.")).toBeVisible({ timeout: 5_000 });
  const partial = await story.locator(".answer").innerText();

  // Reloading shows the same conversation.
  await ana.reload();
  await expect(ana.getByText("You stopped this answer.")).toBeVisible();
  await expect(ana.locator(".answer").last()).toHaveText(partial, { useInnerText: true });

  // Each person sees only their own chats.
  await ben.goto(new URL(ana.url()).pathname);
  await expect(ben.getByRole("alert")).toContainText("No Conversation matches");
  await admin.goto(new URL(ana.url()).pathname);
  await expect(admin.getByRole("alert")).toContainText("No Conversation matches");
  await expect(ben.getByRole("complementary").getByRole("link", { name: /about the sea/ })).toHaveCount(0);
});

test("an answer continues after a reload, and an edited question starts a new branch", async ({
  page: admin,
  browser,
  problems,
}) => {
  await signIn(admin, ADMIN, ADMIN_PASSWORD);
  await expect(admin.getByRole("link", { name: "Administration" })).toBeVisible();
  const cy = await createPerson(admin, browser, problems, "Cy");
  await chooseReasoning(cy, "Deep");
  await send(cy, "Which is larger, 17 or 23?");
  await cy.waitForURL(/\/c\//);
  await expect(cy.getByRole("button", { name: "Thinking" })).toBeVisible();
  await cy.reload();
  const answer = await finishedAnswer(cy);
  await expect(answer).toContainText("23");
  await expect(answer.getByRole("button", { name: "Reasoning" })).toBeVisible();

  await chooseReasoning(cy, "Fast");
  await cy.getByText("Which is larger").last().hover();
  await cy.getByRole("button", { name: "Edit message" }).click();
  await cy.getByRole("textbox", { name: "Edit your message" }).fill("Which is smaller, 5 or 9?");
  await cy.getByRole("textbox", { name: "Edit your message" }).locator("..").getByRole("button", { name: "Send" }).click();
  await expect(cy.getByText("2 / 2")).toBeVisible();
  await expect(await finishedAnswer(cy)).toContainText("5");

  // Search, rename, delete.
  const sidebar = cy.getByRole("complementary");
  await sidebar.getByLabel("Search chats").fill("smaller");
  const row = sidebar.getByRole("link", { name: "Which is larger" });
  await expect(row).toBeVisible();
  await row.hover();
  await sidebar.getByRole("button", { name: /Options for Which/ }).click();
  await cy.getByRole("menuitem", { name: "Rename" }).click();
  await cy.getByRole("textbox", { name: "Name" }).fill("Numbers");
  await cy.getByRole("button", { name: "Save" }).click();
  await expect(sidebar.getByRole("link", { name: "Numbers" })).toBeVisible();
  await sidebar.getByRole("link", { name: "Numbers" }).hover();
  await sidebar.getByRole("button", { name: "Options for Numbers" }).click();
  await cy.getByRole("menuitem", { name: "Delete" }).click();
  await cy.getByRole("button", { name: "Delete" }).click();
  await expect(cy.getByText("Nothing found")).toBeVisible();
});

test("administration pages show the real state", async ({ page }) => {
  await signIn(page, ADMIN, ADMIN_PASSWORD);
  await page.getByRole("link", { name: "Administration" }).click();
  const services = page.getByRole("table", { name: "Services" });
  await expect(services).toContainText("Agent worker");
  // One row is the heading. There is one more service when a sandbox is connected.
  await expect(services.getByText("Working", { exact: true })).toHaveCount((await services.getByRole("row").count()) - 1);
  await page.getByRole("link", { name: "Roles" }).click();
  await expect(page.getByRole("table", { name: /^Roles/ }).getByRole("row")).toHaveCount(8);
  await page.getByRole("link", { name: "Models", exact: true }).click();
  await expect(page.getByRole("table", { name: "Models", exact: true })).toContainText("Ready");
  await page.getByRole("link", { name: "Audit log" }).click();
  await expect(page.getByRole("table", { name: "Audit log" })).toContainText("auth.login");
});
