import { test as setup } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { backendEnv } from "../playwright.config";
import { STATE_FILE, type Seed } from "./fixtures";

// Test-only credentials for the isolated mauvote_e2e database.
const ADMIN = { username: "e2e-admin", password: "e2e admin pass phrase" };
const ELCOM = { username: "NAITS", password: "e2e elcom pass phrase" };

setup("seed an open demo election", () => {
  const backend = path.join(__dirname, "..", "..", "backend");
  const python = path.join(backend, ".venv", "bin", "python");
  const env = { ...process.env, ...backendEnv, MV_BOOTSTRAP_ADMIN_PASSWORD: ADMIN.password };
  try {
    execFileSync(python, ["-m", "app.cli", "create-admin", "--username", ADMIN.username], { cwd: backend, env, stdio: "pipe" });
  } catch {
    // Already exists from an earlier run.
  }
  mkdirSync(path.dirname(STATE_FILE), { recursive: true });
  const csv = path.join(path.dirname(STATE_FILE), "codes.csv");
  execFileSync(
    python,
    ["-m", "app.cli", "seed-demo", "--voters", "6", "--out", csv, "--elcom-password", ELCOM.password],
    { cwd: backend, env, stdio: "pipe" },
  );
  const [, ...rows] = readFileSync(csv, "utf8").trim().split("\n");
  const cells = rows.map((row) => row.split(","));
  const state: Seed = {
    slug: cells[0][3],
    electionId: cells[0][4],
    voters: cells.map((c) => ({ matric: c[0], code: c[2] })),
    elcom: ELCOM,
    admin: ADMIN,
  };
  writeFileSync(STATE_FILE, JSON.stringify(state, null, 2));
});
