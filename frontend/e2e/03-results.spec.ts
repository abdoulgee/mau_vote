import { expect, seed, signIn, test } from "./fixtures";

test("ELCOM closes voting, verifies and publishes; the public sees the winners", async ({ page }) => {
  const { elcom, electionId, slug } = seed();

  // No count is visible to anyone while voting is open.
  await page.goto(`/e/${slug}/results`);
  await expect(page.getByText("Elected")).toHaveCount(0);

  await signIn(page, elcom.username, elcom.password);
  await expect(page).toHaveURL(/\/elcom$/);
  await page.goto(`/elcom/elections/${electionId}`);
  await page.getByRole("button", { name: "Close voting early" }).click();
  await page.getByLabel("Reason (recorded in the audit log)").fill("End-to-end test run");
  await page.getByRole("button", { name: "Close voting", exact: true }).click();

  // The worker seals and counts the ballots in the background.
  await page.goto(`/elcom/elections/${electionId}/results`);
  await expect(async () => {
    await page.reload();
    await expect(page.getByRole("button", { name: "Verify results" })).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 45_000 });

  await expect(page.getByText("Ballots cast").locator("..")).toContainText("3");
  await page.getByRole("button", { name: "Verify results" }).click();
  await page.getByRole("button", { name: "Publish results" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Publish" }).click();
  await expect(page.getByLabel("Public results link")).toBeVisible();

  // Public results, signed out.
  await page.context().clearCookies();
  await page.goto(`/e/${slug}/results`);
  await expect(page.getByRole("heading", { name: "President" })).toBeVisible();
  await expect(page.getByText("Elected").first()).toBeVisible();
  await expect(page.getByText("Result hash:").first()).toBeAttached();

  // The printable report (Print / Save as PDF): no navigation, a titled heading, the fingerprints.
  await page.emulateMedia({ media: "print" });
  await expect(page.getByText(/^Official results, published/)).toBeVisible();
  await expect(page.getByRole("link", { name: "← Election page" })).toBeHidden();
  await expect(page.getByRole("button", { name: "Print / Save as PDF" })).toBeHidden();
  await page.pdf({ path: test.info().outputPath("results.pdf"), format: "A4" });
});
