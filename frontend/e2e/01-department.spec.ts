import { expect, seed, signIn, test } from "./fixtures";

function randomLetters(length: number): string {
  return Array.from({ length }, () => String.fromCharCode(65 + Math.floor(Math.random() * 26))).join("");
}

test("admin creates a department and its ELCOM sets a password with the setup link", async ({ page }) => {
  const { admin } = seed();
  const code = randomLetters(6);
  const username = `E2E${code}`;

  await signIn(page, admin.username, admin.password);
  await expect(page).toHaveURL(/\/admin$/);

  await page.goto("/admin/departments");
  await page.getByRole("button", { name: "New department" }).click();
  await page.getByLabel("Department name").fill(`End-to-end ${code}`);
  await page.getByLabel("Department code").fill(code);
  await page.getByLabel("Management body").fill(`E2E ${code}`);
  await page.getByLabel("Login username").fill(username);
  await page.getByRole("button", { name: "Create department" }).click();

  const link = await page.getByLabel("Setup link").inputValue();
  expect(link).toContain("/reset-password/");

  // The committee opens the one-time link in a fresh browser.
  await page.context().clearCookies();
  await page.goto(new URL(link).pathname);
  const password = "a fresh committee pass phrase";
  await page.getByLabel("New password").fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Save password" }).click();

  await expect(page.getByText("Password saved")).toBeVisible();
  // The link works once only.
  await page.goto(new URL(link).pathname);
  await page.getByLabel("New password").fill("another pass phrase entirely");
  await page.getByLabel("Confirm password").fill("another pass phrase entirely");
  await page.getByRole("button", { name: "Save password" }).click();
  await expect(page.locator("main").getByRole("alert")).toBeVisible();
  await expect(page.getByText("Password saved")).toHaveCount(0);

  await signIn(page, username, password);
  await expect(page).toHaveURL(/\/elcom$/);

  // Admin areas stay closed to a department account.
  await page.goto("/admin/departments");
  await expect(page).not.toHaveURL(/\/admin\/departments$/);
});
