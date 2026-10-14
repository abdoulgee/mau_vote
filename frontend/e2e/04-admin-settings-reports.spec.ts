import { expect, seed, signIn, test } from "./fixtures";

test("admin changes retention settings and reads the reports", async ({ page }) => {
  const { admin } = seed();
  await signIn(page, admin.username, admin.password);
  await expect(page).toHaveURL(/\/admin$/);

  await page.getByRole("link", { name: "Settings" }).click();
  const pii = page.getByLabel("Delete contact details after (days)");
  const original = await pii.inputValue();
  await pii.fill("120");
  await page.getByRole("button", { name: "Save retention" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.reload();
  await expect(pii).toHaveValue("120");
  // Put it back so repeated runs start from the same state.
  await pii.fill(original);
  await page.getByRole("button", { name: "Save retention" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  // The election counted in 03-results appears in the participation report.
  await page.getByRole("link", { name: "Reports" }).click();
  await expect(page.getByRole("heading", { name: "Registry oversight" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Participation" })).toBeVisible();
  await expect(page.getByRole("cell", { name: /IFT — NAITS Demo Election/ }).first()).toBeVisible();
  await expect(page.locator('a[href="/api/v1/admin/reports/participation/export"]')).toBeVisible();
});
