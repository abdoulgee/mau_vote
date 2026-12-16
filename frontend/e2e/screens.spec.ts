/**
 * Screenshot every page for a visual review (not part of the test run).
 *
 *   SHOTS_DIR=/tmp/shots npm run screens                     # phone, 390px wide
 *   SHOTS_DIR=/tmp/shots SHOTS_WIDTH=1280 npm run screens    # desktop
 *
 * It closes and publishes the seeded election, so it runs on its own.
 */
import type { Page } from "@playwright/test";

import { expect, seed, signIn, test } from "./fixtures";

const DIR = process.env.SHOTS_DIR!;
const WIDTH = Number(process.env.SHOTS_WIDTH ?? 390);
let n = 0;
async function shot(page: Page, name: string) {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(250);
  n += 1;
  await page.screenshot({ path: `${DIR}/${String(n).padStart(2, "0")}-${name}.png`, fullPage: true });
}

test.skip(!DIR, "set SHOTS_DIR to take screenshots");
test.use({ viewport: { width: WIDTH, height: 844 } });
test.setTimeout(240_000);

test("screens", async ({ page, browser }) => {
  const { slug, electionId, voters, elcom, admin } = seed();

  // Student flow
  await page.goto("/"); await shot(page, "home");
  await page.goto(`/e/${slug}`); await shot(page, "election");
  await page.goto(`/e/${slug}/register`); await shot(page, "register");
  await page.goto(`/e/${slug}/status`); await shot(page, "status");
  await page.goto(`/e/${slug}/vote`); await shot(page, "vote-checkin");
  await page.getByLabel("Matric number").fill(voters[0].matric);
  await page.getByLabel("Voting code").fill(voters[0].code);
  await page.getByRole("button", { name: "Continue to ballot" }).click();
  await expect(page.getByText("Position 1 of 4")).toBeVisible();
  await page.getByRole("radio").first().click();
  await shot(page, "ballot-position");
  for (let i = 0; i < 3; i++) {
    if (i > 0) await page.getByRole("radio").first().click();
    await page.getByRole("button", { name: "Next" }).click();
  }
  await page.getByRole("radio", { name: "Yes", exact: true }).click();
  await shot(page, "ballot-unopposed");
  await page.getByRole("button", { name: "Review" }).click();
  await shot(page, "ballot-review");
  await page.getByRole("button", { name: "Submit my vote" }).click();
  await expect(page.getByRole("heading", { name: "Your vote has been recorded" })).toBeVisible();
  await shot(page, "ballot-done");

  // ELCOM
  const elcomPage = await (await browser.newContext({ viewport: { width: WIDTH, height: 844 } })).newPage();
  await elcomPage.goto("/login"); await shot(elcomPage, "login");
  await signIn(elcomPage, elcom.username, elcom.password);
  await expect(elcomPage).toHaveURL(/\/elcom$/);
  await shot(elcomPage, "elcom-overview");
  // A fresh draft, to see the setup steps.
  await elcomPage.goto("/elcom/elections");
  await elcomPage.getByRole("button", { name: "New election" }).click();
  await elcomPage.getByLabel("Title").fill("Screens draft election");
  await elcomPage.getByRole("button", { name: "Create" }).click();
  await elcomPage.waitForURL(/\/ballot$/);
  await elcomPage.goto(elcomPage.url().replace(/\/ballot$/, ""));
  await shot(elcomPage, "elcom-draft-steps");

  for (const [path, name] of [
    ["/elcom/elections", "elcom-elections"],
    [`/elcom/elections/${electionId}`, "elcom-election-overview"],
    [`/elcom/elections/${electionId}/ballot`, "elcom-ballot"],
    [`/elcom/elections/${electionId}/settings`, "elcom-settings"],
    [`/elcom/elections/${electionId}/voter-form`, "elcom-voter-form"],
    [`/elcom/elections/${electionId}/voters`, "elcom-voters"],
    ["/elcom/settings", "elcom-settings"],
    ["/elcom/profile", "elcom-profile"],
  ]) {
    await elcomPage.goto(path); await shot(elcomPage, name);
  }
  await elcomPage.goto(`/elcom/elections/${electionId}`);
  await elcomPage.getByRole("button", { name: "Close voting", exact: true }).click();
  await elcomPage.getByLabel("Note for the audit log (optional)").fill("Screenshot run");
  await shot(elcomPage, "elcom-close-dialog");
  await elcomPage.getByRole("button", { name: "Yes, close voting" }).click();
  await elcomPage.goto(`/elcom/elections/${electionId}/results`);
  await expect(async () => {
    await elcomPage.reload();
    await expect(elcomPage.getByRole("button", { name: "Verify results" })).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 45_000 });
  await shot(elcomPage, "elcom-results-verify");
  await elcomPage.getByRole("button", { name: "Verify results" }).click();
  await elcomPage.getByRole("button", { name: "Publish results" }).click();
  await elcomPage.getByRole("dialog").getByRole("button", { name: "Publish" }).click();
  await expect(elcomPage.getByLabel("Public results link")).toBeVisible();
  await shot(elcomPage, "elcom-results-published");
  await elcomPage.goto("/elcom/history"); await shot(elcomPage, "elcom-history");

  await page.goto(`/e/${slug}/results`); await shot(page, "public-results");
  await page.goto(`/history/IFT`); await shot(page, "public-history");

  // Admin
  const adminPage = await (await browser.newContext({ viewport: { width: WIDTH, height: 844 } })).newPage();
  await signIn(adminPage, admin.username, admin.password);
  await expect(adminPage).toHaveURL(/\/admin$/);
  await shot(adminPage, "admin-dashboard");
  if (WIDTH < 768) {
    await adminPage.getByRole("button", { name: "More" }).click();
    await shot(adminPage, "admin-more-sheet");
    await adminPage.getByRole("button", { name: "More" }).click();
  }
  for (const [path, name] of [
    ["/admin/departments", "admin-departments"],
    ["/admin/elections", "admin-elections"],
    [`/admin/elections/${electionId}`, "admin-election"],
    [`/admin/elections/${electionId}/voters`, "admin-election-voters"],
    [`/admin/elections/${electionId}/results`, "admin-election-results"],
    ["/admin/candidates", "admin-candidates"],
    ["/admin/reports", "admin-reports"],
    ["/admin/audit", "admin-audit"],
    ["/admin/settings", "admin-settings"],
    ["/admin/university", "admin-university"],
    ["/admin/profile", "admin-profile"],
  ]) {
    await adminPage.goto(path); await shot(adminPage, name);
  }
  await adminPage.goto("/admin/departments");
  await adminPage.getByRole("link", { name: /IFT/ }).first().click();
  await shot(adminPage, "admin-department");
  await adminPage.goto("/admin/departments");
  await adminPage.getByRole("button", { name: "New department" }).click();
  await shot(adminPage, "admin-new-department");
});
