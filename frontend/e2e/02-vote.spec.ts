import type { Page } from "@playwright/test";

import { expect, seed, test } from "./fixtures";

async function vote(page: Page, slug: string, voter: { matric: string; code: string }) {
  await page.goto(`/e/${slug}/vote`);
  await page.getByLabel("Matric number").fill(voter.matric);
  await page.getByLabel("Voting code").fill(voter.code);
  await page.getByRole("button", { name: "Continue to ballot" }).click();

  // President, General Secretary, Financial Secretary: pick the first candidate.
  for (let i = 0; i < 3; i++) {
    await expect(page.getByText(`Position ${i + 1} of 4`)).toBeVisible();
    await page.getByRole("radio").first().click();
    await page.getByRole("button", { name: "Next" }).click();
  }
  // PRO is unopposed: a Yes/No question.
  await page.getByRole("radio", { name: "Yes", exact: true }).click();
  await page.getByRole("button", { name: "Review" }).click();

  await expect(page.getByRole("heading", { name: "Review your choices" })).toBeVisible();
  await page.getByRole("button", { name: "Submit my vote" }).click();
  await expect(page.getByRole("heading", { name: "Your vote has been recorded" })).toBeVisible();
}

test("voters vote in the booth, and nobody can vote twice", async ({ page }) => {
  const { slug, voters } = seed();
  for (const voter of voters.slice(0, 3)) await vote(page, slug, voter);

  // Second attempt with the same matric number and code is refused.
  await page.goto(`/e/${slug}/vote`);
  await page.getByLabel("Matric number").fill(voters[0].matric);
  await page.getByLabel("Voting code").fill(voters[0].code);
  await page.getByRole("button", { name: "Continue to ballot" }).click();
  await expect(page.locator("main").getByRole("alert")).toContainText("already been recorded");
});

test("a wrong voting code does not open a ballot", async ({ page }) => {
  const { slug, voters } = seed();
  await page.goto(`/e/${slug}/vote`);
  await page.getByLabel("Matric number").fill(voters[5].matric);
  await page.getByLabel("Voting code").fill("ZZZZ-ZZZZ-ZZZZ");
  await page.getByRole("button", { name: "Continue to ballot" }).click();
  await expect(page.locator("main").getByRole("alert")).toBeVisible();
  await expect(page.getByText("Position 1 of 4")).toHaveCount(0);
});
