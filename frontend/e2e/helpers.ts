import { type Browser, expect, type Page, test as base } from "@playwright/test";

export const ADMIN = process.env.E2E_ADMIN ?? "root";
export const ADMIN_PASSWORD = process.env.E2E_PASSWORD ?? "";

/** Fails a test in which the page asks any other server for anything, or logs an error. */
export function watch(page: Page, problems: string[]) {
  page.on("request", (request) => {
    const url = new URL(request.url());
    const own = new URL(process.env.E2E_URL ?? "https://localhost").host;
    if (!["data:", "blob:"].includes(url.protocol) && url.host !== own) problems.push(`Outside request: ${url}`);
  });
  page.on("pageerror", (error) => problems.push(`Page error: ${error.message}`));
  page.on("console", (message) => {
    // The whiteboard library waits for an event that browsers are giving up. That has no effect here.
    const known = ["Failed to load resource", "unload is not allowed in this document", "for subsetting", "glyph subsetting"];
    if (message.type() === "error" && !known.some((text) => message.text().includes(text))) {
      problems.push(`Console: ${message.text()}`);
    }
  });
}

export const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page }, use) => {
      const problems: string[] = [];
      watch(page, problems);
      await use(problems);
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
});

export async function signIn(page: Page, username: string, password: string) {
  await page.goto("/");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** An administrator makes the account, and the person replaces the first password. */
export async function createPerson(admin: Page, browser: Browser, problems: string[], name: string, role = "Standard User") {
  const username = `${name}-${Date.now().toString(36)}`;
  const password = "their own long sentence";
  await admin.goto("/admin/users");
  await admin.getByRole("button", { name: "Add user" }).click();
  await admin.getByLabel("Name", { exact: true }).fill(name);
  await admin.getByLabel("Username").fill(username);
  await admin.getByLabel("Role").selectOption({ label: role });
  await admin.getByLabel("First password").fill("a first long password");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText("The account was created.").first()).toBeVisible();

  const page = await (await browser.newContext({ ignoreHTTPSErrors: true })).newPage();
  watch(page, problems);
  await signIn(page, username, "a first long password");
  await page.getByLabel("Current password").fill("a first long password");
  await page.getByLabel("New password", { exact: true }).fill(password);
  await page.getByLabel("Repeat the new password").fill(password);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("heading", { name: /What are you working on/ })).toBeVisible();
  return page;
}

export async function chooseReasoning(page: Page, level: string) {
  await page.getByRole("button", { name: /reasoning$/ }).click();
  await page.getByRole("menuitemradio", { name: new RegExp(`^${level}`) }).click();
}

export async function send(page: Page, text: string) {
  await page.getByRole("textbox", { name: "Message" }).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

/** The finished answer at the end of the conversation. */
export async function finishedAnswer(page: Page) {
  const answer = page.getByRole("article", { name: "Answer" }).last();
  await expect(answer.getByRole("button", { name: "Copy answer" })).toBeVisible();
  return answer;
}
