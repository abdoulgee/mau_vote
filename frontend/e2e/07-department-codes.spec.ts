import { expect, seed, signIn, test } from "./fixtures";

test("ELCOM adds an extra matric code in department settings", async ({ page }) => {
  const { elcom } = seed();
  await signIn(page, elcom.username, elcom.password);
  await expect(page).toHaveURL(/\/elcom$/);

  await page.goto("/elcom/settings");
  await expect(page.getByRole("heading", { name: "Department settings" })).toBeVisible();
  await page.getByLabel("New matric code").fill("int");
  await page.getByRole("button", { name: "Add code" }).click();
  await page.getByRole("button", { name: "Save codes" }).click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();

  await page.reload();
  const codes = page.getByRole("list", { name: "Accepted codes" });
  await expect(codes.getByText("INT")).toBeVisible();

  // Remove it again so repeated runs start from the same state.
  await page.getByRole("button", { name: "Remove INT" }).click();
  await page.getByRole("button", { name: "Save codes" }).click();
  await expect(codes.getByText("INT")).toHaveCount(0);
});
