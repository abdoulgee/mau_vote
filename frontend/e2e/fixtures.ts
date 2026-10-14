import { expect, test as base, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

export type Seed = {
  slug: string;
  electionId: string;
  voters: { matric: string; code: string }[];
  elcom: { username: string; password: string };
  admin: { username: string; password: string };
};

export const STATE_FILE = path.join(__dirname, ".state", "seed.json");

export function seed(): Seed {
  return JSON.parse(readFileSync(STATE_FILE, "utf8"));
}

/**
 * Every test fails if the browser reports a Content-Security-Policy violation
 * or an uncaught page error: the strict nonce policy must never break a page.
 */
export const test = base.extend<{ guard: void }>({
  guard: [
    async ({ page }, use) => {
      const problems: string[] = [];
      page.on("console", (message) => {
        if (message.type() === "error" && /Content.Security.Policy|Refused to (load|execute|apply)/i.test(message.text())) {
          problems.push(`CSP: ${message.text()}`);
        }
      });
      page.on("pageerror", (error) => problems.push(`page error: ${error.message}`));
      await use();
      expect(problems, problems.join("\n")).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };

export async function signIn(page: Page, username: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}
