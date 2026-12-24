import { expect, type Page } from "@playwright/test";
import { execSync } from "node:child_process";

import { ADMIN, ADMIN_PASSWORD, chooseReasoning, createPerson, finishedAnswer, send, signIn, test } from "./helpers";

// The two rules of this phase: an imported skill runs only after a review, and a run that waits for an
// answer is still waiting after the server was started again.

const RESTART = process.env.E2E_RESTART ?? "docker compose -p dmdegpt restart web agent-worker chat-worker scheduler";

async function restart(page: Page) {
  execSync(RESTART, { stdio: "pipe" });
  await expect(async () => expect((await page.request.get("/api/auth/session")).status()).toBe(200)).toPass({ timeout: 60_000 });
}

test("a skill from a ZIP file runs only after a review", async ({ page: admin, browser, problems }) => {
  test.setTimeout(240_000);
  await signIn(admin, ADMIN, ADMIN_PASSWORD);
  await expect(admin.getByRole("heading", { name: /What are you working on/ })).toBeVisible();
  const page = await createPerson(admin, browser, problems, "Skilled");

  await page.goto("/skills");
  await page.getByLabel("ZIP file with a skill").setInputFiles("e2e/files/word-count.zip");
  await expect(page.getByRole("heading", { name: "word-count" })).toBeVisible();
  await expect(page.getByText(/nobody can use it, not even you/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Use in a chat" })).toHaveCount(0);
  const id = page.url().split("/").pop();

  // Not in the list of the chat either, and the server refuses it when a program asks.
  await page.goto("/");
  await page.getByRole("textbox", { name: "Message" }).fill("/");
  await expect(page.getByRole("option", { name: /meeting-minutes/ })).toBeVisible();
  await expect(page.getByRole("option", { name: /word-count/ })).toHaveCount(0);
  await page.goto(`/skills/${id}`);
  const ask = page.getByRole("button", { name: "Ask for a review" });
  if (await ask.isVisible()) await ask.click();
  await expect(page.getByText("This version waits for a review")).toBeVisible();

  await admin.goto("/admin/skills");
  const waiting = admin.getByRole("listitem").filter({ hasText: "word-count" }).filter({ hasText: "Skilled" }).first();
  await waiting.getByRole("button", { name: "Review" }).click();
  await expect(waiting.getByText("scripts/count.py").first()).toBeVisible();
  await waiting.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(admin.getByText("word-count can be used now.").first()).toBeVisible();

  await page.reload();
  await page.getByRole("button", { name: "Use in a chat" }).click();
  await chooseReasoning(page, "Fast");
  await send(page, "How many words does this text have: one two three four five six seven");
  const answer = await finishedAnswer(page);
  await answer.getByRole("button", { name: /How the agent worked/ }).click();
  await expect(answer.getByRole("list", { name: "Steps" })).toBeVisible();

  // What was used is on record for the administrator.
  await admin.reload();
  await expect(admin.getByRole("table", { name: "How skills were used" }).getByRole("row").filter({ hasText: "word-count" }).first()).toBeVisible();
});

test("a workflow that waits for an answer survives a restart", async ({ page, problems }) => {
  test.setTimeout(240_000);
  const asked = `Is this greeting good? ${Date.now().toString(36)}`;
  await signIn(page, ADMIN, ADMIN_PASSWORD);
  await page.getByRole("link", { name: "Skills and workflows" }).click();
  await page.goto("/workflows/new");
  await page.getByLabel("Name").fill("Greeting");
  await page.getByRole("button", { name: "Go on" }).click();
  const steps = page.getByRole("application");
  await steps.getByText("First step").click();
  await page.getByLabel("Task").fill("Write one short sentence that welcomes a guest. The subject is: ");
  await page.getByRole("button", { name: "Topic", exact: true }).click();
  await expect(page.getByLabel("Task")).toHaveValue(/\{\{.+\}\}/);

  // The question goes between the agent and the result.
  await page.getByRole("button", { name: "Ask me" }).click();
  await page.getByLabel("Question").fill(asked);
  await expect(page.getByRole("button", { name: "Remove the arrow to Result" })).toBeVisible();
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await page.getByRole("dialog").getByLabel("Topic").fill("a harbour town");
  await page.getByRole("dialog").getByRole("button", { name: "Start" }).click();

  const question = page.getByRole("region", { name: asked });
  await expect(question).toBeVisible({ timeout: 90_000 });
  await restart(page);
  await page.reload();
  await expect(question).toBeVisible();
  await page.goto("/approvals");
  await expect(question).toBeVisible();
  await question.getByRole("link", { name: /Greeting/ }).click();
  await question.getByRole("button", { name: "Yes, go on" }).click();
  await expect(page.getByRole("link", { name: "Open as a document" })).toBeVisible({ timeout: 90_000 });
  problems.splice(0, problems.length, ...problems.filter((text) => !text.includes("WebSocket")));
});

test("an agent asks before it adds something to a project, and a no changes nothing", async ({ page }) => {
  test.setTimeout(240_000);
  await signIn(page, ADMIN, ADMIN_PASSWORD);
  await expect(page.getByRole("heading", { name: /What are you working on/ })).toBeVisible();
  const stamp = Date.now().toString(36);

  // A small model finds the right tool when the skill allows only one.
  await page.goto("/skills/new");
  await page.getByLabel("Name").fill(`keep-note-${stamp}`);
  await page.getByLabel("Description").fill("Keep a text as a note. Use it when the user wants to keep something.");
  await page.getByLabel("Instructions for the model").fill("Call save_note one time with the title and the text of the user. Then say that it is done.");
  await page.getByRole("checkbox", { name: /^Save a note/ }).check();
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("This version is a draft")).toBeVisible();

  await page.goto("/projects");
  await page.getByRole("button", { name: "New project" }).first().click();
  await page.getByRole("dialog").getByLabel("Name").fill(`Harbour ${stamp}`);
  await page.getByRole("dialog").getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { name: `Harbour ${stamp}` })).toBeVisible();
  const project = page.url();
  const question = page.getByRole("region", { name: /Add the note/ });
  for (const [answer, told, count] of [["No", "nothing was changed", 0], ["Allow this once", "Done", 1]] as const) {
    await page.goto(project);
    await chooseReasoning(page, "Fast");
    await page.getByRole("textbox", { name: "Message" }).fill("/keep-note");
    await page.getByRole("option", { name: new RegExp(`keep-note-${stamp}`) }).click();
    await send(page, "Keep this note. Title: Opening hours. Text: The harbour opens at six.");
    await question.getByRole("button", { name: answer, exact: true }).click({ timeout: 90_000 });
    // Whatever the model claims, the page says what happened.
    const changes = (await finishedAnswer(page)).getByRole("list", { name: "What was changed" });
    await expect(changes.getByRole("listitem").first()).toContainText(told);
    await page.goto(`${project}/notes`);
    await expect(page.getByRole("link", { name: "New note" })).toBeVisible();
    await expect(page.getByRole("main").getByRole("link", { name: /Opening hours/ })).toHaveCount(count);
  }
});
