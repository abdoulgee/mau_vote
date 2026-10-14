import { defineConfig } from "@playwright/test";

/**
 * End-to-end tests against the PRODUCTION build (next build + next start),
 * so the strict nonce Content-Security-Policy is exercised for real.
 *
 * Isolation: own database (mauvote_e2e on the dev PostgreSQL container),
 * own ports (API 8100, web 3100) and in-memory rate limits, so a running
 * `python3 run.py` dev session and its data are never touched.
 *
 *   npm run test:e2e
 */
const API_PORT = 8100;
const WEB_PORT = 3100;
const E2E_DB = "postgresql+psycopg://postgres:postgres@localhost:5433/mauvote_e2e";

const RESET_DB =
  `../backend/.venv/bin/python -c "import psycopg; psycopg.connect('postgresql://postgres:postgres@localhost:5433/postgres',` +
  ` autocommit=True).execute('DROP DATABASE IF EXISTS mauvote_e2e WITH (FORCE)')"`;

export const backendEnv = {
  MV_DATABASE_URL: E2E_DB,
  MV_REDIS_URL: "",
  MV_APP_ORIGIN: `http://localhost:${WEB_PORT}`,
  MV_COOKIE_SECURE: "false",
  MV_SCHEDULER_INTERVAL_SECONDS: "2",
  MV_RATE_LIMIT_MULTIPLIER: "50",
};

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 90_000,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    // Uses the installed Google Chrome: no browser download needed.
    channel: "chrome",
    headless: true,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /seed\.setup\.ts/ },
    { name: "chrome", dependencies: ["setup"], testMatch: /\.spec\.ts/ },
  ],
  webServer: [
    {
      // Fresh database every run (run.py recreates and migrates it). The drop is
      // allowed to fail on the very first run, before the container exists.
      command: `(${RESET_DB} || true) && python3 ../backend/run.py --no-reload --port ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      env: backendEnv,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
    },
    {
      command: `npm run build && npx next start -p ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}/login`,
      env: { API_INTERNAL_URL: `http://localhost:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});
