import { expect, type Page } from "@playwright/test";

import { ADMIN, ADMIN_PASSWORD, chooseReasoning, createPerson, finishedAnswer, send, signIn, test } from "./helpers";

interface Plan {
  name: string;
  budget: string;
  manager: string;
}

const tab = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Project" }).getByRole("link", { name, exact: true }).click();

/** A project with instructions, a document and something remembered. Gives its address. */
async function createProject(page: Page, { name, budget, manager }: Plan) {
  await page.getByRole("link", { name: "Projects" }).first().click();
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  const url = page.url();

  await tab(page, "Settings");
  await page.getByLabel("Instructions for the AI").fill("Answer in one short sentence.");
  await page.getByRole("button", { name: "Save instructions" }).click();
  await expect(page.getByText("Saved as version 1.").first()).toBeVisible();

  await tab(page, "Memory");
  await page.getByRole("button", { name: "Add something to remember" }).click();
  await page.getByLabel("What to remember").fill(`The site manager is ${manager}.`);
  await page.getByRole("button", { name: "Remember", exact: true }).click();
  await expect(page.getByRole("list", { name: "Memory" }).getByText(manager)).toBeVisible();

  await tab(page, "Sources");
  await page.getByRole("link", { name: /Project files/ }).click();
  await page.getByRole("button", { name: "Paste text" }).click();
  await page.getByLabel("Title").fill("Budget decision");
  await page.getByLabel("Text", { exact: true }).fill(`# Budget\n\nThe approved budget is ${budget} million rupees.`);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("row", { name: /Budget decision/ }).getByText("Ready")).toBeVisible({ timeout: 90_000 });
  return url;
}

async function ask(page: Page, project: string, question: string) {
  await page.goto(project);
  await expect(page.getByRole("list", { name: "Sources" })).toContainText("Sources of this project");
  await chooseReasoning(page, "Fast");
  await send(page, question);
  await page.waitForURL(/\/c\//);
  return finishedAnswer(page);
}

test("two projects keep their own context, and only members reach them", async ({ page: admin, browser, problems }) => {
  test.setTimeout(400_000);
  await signIn(admin, ADMIN, ADMIN_PASSWORD);
  await expect(admin.getByRole("link", { name: "Administration" })).toBeVisible();
  const stamp = Date.now().toString(36);
  const ana = await createPerson(admin, browser, problems, "Ana");
  const ben = await createPerson(admin, browser, problems, `Ben${stamp}`);
  const bridge = { name: `Bridge ${stamp}`, budget: "41", manager: "Petra" };
  const tunnel = { name: `Tunnel ${stamp}`, budget: "87", manager: "Omar" };
  const bridgeUrl = await createProject(ana, bridge);
  const tunnelUrl = await createProject(ana, tunnel);

  // The same question has a different answer in each project, with its own source.
  for (const [url, own, other] of [[bridgeUrl, bridge, tunnel], [tunnelUrl, tunnel, bridge]] as const) {
    const answer = await ask(ana, url, "What is the approved budget?");
    await expect(answer).toContainText(own.budget);
    await expect(answer).not.toContainText(other.budget);
    await answer.getByRole("button", { name: /Used project instructions and 1 memory/ }).click();
    const told = ana.getByRole("dialog");
    await expect(told).toContainText(`The site manager is ${own.manager}.`);
    await expect(told).not.toContainText(other.manager);
    await told.getByRole("button", { name: "Close" }).click();
  }

  // Without documents, the memory of the project alone answers.
  await ana.goto(bridgeUrl);
  await ana.getByRole("button", { name: "Remove Sources of this project" }).click();
  await chooseReasoning(ana, "Fast");
  await send(ana, "Who is the site manager?");
  await ana.waitForURL(/\/c\//);
  await expect(await finishedAnswer(ana)).toContainText("Petra");

  // An answer becomes a note that members can read, while the chat stays private.
  await ask(ana, bridgeUrl, "What is the approved budget?");
  const chatUrl = ana.url();
  await ana.getByRole("button", { name: "Keep as a note" }).click();
  await ana.getByLabel("Title").fill("Approved budget");
  await ana.getByLabel("Where").selectOption({ label: `Notes of ${bridge.name}, for every member` });
  await ana.getByRole("button", { name: "Keep", exact: true }).click();
  await expect(ana.getByRole("article", { name: "Note" })).toContainText("41");
  const noteUrl = ana.url();
  await expect(ana.getByRole("region", { name: "Sources of this answer" })).toContainText("Budget decision");

  for (const url of [bridgeUrl, noteUrl, `${bridgeUrl}/sources`]) {
    await ben.goto(url);
    await expect(ben.getByRole("alert")).toBeVisible();
  }
  await ana.goto(`${bridgeUrl}/settings`);
  await ana.getByLabel("Add people or groups").fill(`Ben${stamp}`);
  await ana.getByRole("list", { name: "Matches" }).getByRole("button", { name: `Ben${stamp}` }).click();
  await ana.getByRole("button", { name: "Save members" }).click();
  await expect(ana.getByText("The members were saved.").first()).toBeVisible();

  await ben.goto(noteUrl);
  await expect(ben.getByRole("article", { name: "Note" })).toContainText("41");
  await expect(ben.getByRole("button", { name: "Edit" })).toHaveCount(0);
  await ben.getByRole("region", { name: "Sources of this answer" }).getByRole("button").first().click();
  await expect(ben.getByRole("complementary", { name: "Source", exact: true })).toContainText("41 million");
  await ben.goto(chatUrl);
  await expect(ben.getByRole("alert")).toBeVisible();
  await ben.goto(tunnelUrl);
  await expect(ben.getByRole("alert")).toBeVisible();
  await expect(await ask(ben, bridgeUrl, "What is the approved budget?")).toContainText("41");
  const benChat = ben.url();
  await ben.goto(`${bridgeUrl}/memory`);
  await expect(ben.getByText("The site manager is Petra.")).toBeVisible();
  await expect(ben.getByRole("button", { name: "Add something to remember" })).toHaveCount(0);
  await ben.goto(`${bridgeUrl}/activity`);
  await expect(ben.getByRole("list", { name: "Activity" })).toContainText("changed the members");

  // Once removed, everything closes again, the member's own chat in the project included.
  await ana.getByRole("button", { name: `Remove Ben${stamp}` }).click();
  await ana.getByRole("button", { name: "Save members" }).click();
  await expect(ana.getByRole("button", { name: "Save members" })).toBeDisabled();
  for (const url of [bridgeUrl, noteUrl, benChat]) {
    await ben.goto(url);
    await expect(ben.getByRole("alert")).toBeVisible();
  }
});

test("a person sees, edits, turns off and deletes what is remembered", async ({ page: admin, browser, problems }) => {
  test.setTimeout(240_000);
  await signIn(admin, ADMIN, ADMIN_PASSWORD);
  await expect(admin.getByRole("link", { name: "Administration" })).toBeVisible();
  const page = await createPerson(admin, browser, problems, "Mia");

  await chooseReasoning(page, "Fast");
  await send(page, "My dog is called Bruno.");
  await page.waitForURL(/\/c\//);
  await finishedAnswer(page);
  await page.getByRole("article", { name: "Your message" }).hover();
  await page.getByRole("button", { name: "Remember" }).click();
  await page.getByLabel("What to remember").fill("The user's dog is called Bruno.");
  await page.getByRole("dialog").getByRole("button", { name: "Remember" }).click();
  await expect(page.getByText("Later answers will know this.").first()).toBeVisible();

  const askAboutDog = async () => {
    await page.goto("/");
    await chooseReasoning(page, "Fast");
    await send(page, "What is my dog called?");
    await page.waitForURL(/\/c\//);
    return finishedAnswer(page);
  };
  const answer = await askAboutDog();
  await expect(answer).toContainText("Bruno");
  await expect(answer.getByRole("button", { name: "Used 1 memory" })).toBeVisible();

  await page.goto("/settings");
  const memory = page.getByRole("region", { name: "Memory" });
  await memory.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("What to remember").fill("The user's dog is called Rex.");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(memory.getByText("The user's dog is called Rex.")).toBeVisible();
  await expect(await askAboutDog()).toContainText("Rex");

  await page.goto("/settings");
  await memory.getByRole("switch").click();
  await expect(memory.getByText(/turned off/)).toBeVisible();
  const without = await askAboutDog();
  await expect(without).not.toContainText(/Rex|Bruno/);
  await expect(without.getByRole("button", { name: /^Used/ })).toHaveCount(0);

  await page.goto("/settings");
  await memory.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Forget", exact: true }).click();
  await expect(memory.getByText("Nothing is remembered yet")).toBeVisible();

  // A temporary chat offers no way to keep anything.
  await page.goto("/");
  await page.getByRole("button", { name: "Temporary" }).click();
  await chooseReasoning(page, "Fast");
  await send(page, "Say hello.");
  await page.waitForURL(/\/c\//);
  await finishedAnswer(page);
  await page.getByRole("article", { name: "Your message" }).hover();
  await expect(page.getByRole("button", { name: "Edit message" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remember" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Keep as a note" })).toHaveCount(0);
});
