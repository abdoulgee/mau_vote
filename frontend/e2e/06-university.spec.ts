import { expect, seed, signIn, test } from "./fixtures";

test("admin updates the Vice-Chancellor and the home page shows it", async ({ page }) => {
  const { admin } = seed();
  await signIn(page, admin.username, admin.password);
  await expect(page).toHaveURL(/\/admin$/);

  await page.goto("/admin/university");
  await expect(page.getByRole("heading", { name: "University", exact: true })).toBeVisible();
  const name = page.getByLabel("Full name with title").first();
  const original = await name.inputValue();
  await name.fill("Prof. Test Vice-Chancellor");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved. The home page shows the new details.")).toBeVisible();

  await page.goto("/");
  const leadership = page.locator("#leadership");
  await expect(leadership.getByText("Prof. Test Vice-Chancellor")).toBeVisible();
  await expect(leadership.getByText("Deputy Vice-Chancellor, Administration")).toBeVisible();

  // Put it back so repeated runs start from the same state.
  await page.goto("/admin/university");
  await page.getByLabel("Full name with title").first().fill(original);
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved. The home page shows the new details.")).toBeVisible();
});
