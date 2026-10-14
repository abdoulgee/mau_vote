import { expect, seed, test } from "./fixtures";

// The app's own security baseline (Nginx adds HSTS and repeats these in production).

const PAGES = ["/", "/login", "/admin/settings"];

for (const path of PAGES) {
  test(`page ${path} sends a strict policy`, async ({ request }) => {
    const response = await request.get(path, { maxRedirects: 0 });
    const h = response.headers();
    const csp = h["content-security-policy"] ?? "";
    const scriptSrc = csp.split(";").find((d) => d.trim().startsWith("script-src")) ?? "";
    expect(scriptSrc).toMatch(/'nonce-[A-Za-z0-9+/=]+'/);
    expect(scriptSrc).toContain("'strict-dynamic'");
    expect(scriptSrc).not.toContain("'unsafe-inline'");
    expect(scriptSrc).not.toContain("'unsafe-eval'");
    for (const directive of ["frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'", "form-action 'self'"]) {
      expect(csp).toContain(directive);
    }
    expect(h["x-frame-options"]).toBe("DENY");
    expect(h["x-content-type-options"]).toBe("nosniff");
    expect(h["referrer-policy"]).toBe("strict-origin-when-cross-origin");
    expect(h["x-powered-by"]).toBeUndefined();
  });
}

test("every page load gets a different nonce", async ({ request }) => {
  const nonce = async () =>
    /'nonce-([^']+)'/.exec((await request.get("/login")).headers()["content-security-policy"] ?? "")?.[1];
  expect(await nonce()).not.toEqual(await nonce());
});

test("API responses are not cacheable and cannot be framed or sniffed", async ({ request }) => {
  const response = await request.get("/api/v1/auth/me");
  expect(response.status()).toBe(401);
  const h = response.headers();
  expect(h["cache-control"]).toBe("no-store");
  expect(h["x-content-type-options"]).toBe("nosniff");
  expect(h["content-security-policy"]).toContain("default-src 'none'");
});

test("cross-site API requests are refused", async ({ request }) => {
  const { admin } = seed();
  const response = await request.post("/api/v1/auth/login", {
    headers: { Origin: "https://evil.example" },
    data: { username: admin.username, password: admin.password },
  });
  expect(response.status()).toBe(403);
});

test("the session cookie is HttpOnly and SameSite=Strict", async ({ page }) => {
  const { admin } = seed();
  await page.goto("/login");
  await page.getByLabel("Username").fill(admin.username);
  await page.getByLabel("Password").fill(admin.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/admin$/);
  const session = (await page.context().cookies()).find((c) => c.name === "mv_session");
  expect(session).toBeDefined();
  expect(session!.httpOnly).toBe(true);
  expect(session!.sameSite).toBe("Strict");
  // Not readable by page scripts.
  expect(await page.evaluate(() => document.cookie)).not.toContain("mv_session");
});
