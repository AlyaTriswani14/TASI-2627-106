import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";
import { resolveSeedPassword, resolveUvBin } from "./e2e/globalSetup";

const FRONTEND_DIR = path.dirname(fileURLToPath(import.meta.url));
const BACKEND_DIR = path.resolve(FRONTEND_DIR, "../backend");

resolveSeedPassword();
const uvBin = resolveUvBin();
const npmCmd = process.platform === "win32" ? "npm.cmd" : "npm";
const backendCmd = `"${uvBin}" run uvicorn app.main:app --host 127.0.0.1 --port 8000`;
const frontendCmd = `${npmCmd} run dev`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  globalSetup: "./e2e/globalSetup.ts",
  use: {
    baseURL: "http://localhost:5173",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "desktop",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1280, height: 800 },
      },
    },
    {
      name: "ponsel",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 390, height: 844 },
        hasTouch: true,
        isMobile: true,
      },
    },
  ],
  webServer: [
    {
      command: backendCmd,
      cwd: BACKEND_DIR,
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
    },
    {
      command: frontendCmd,
      cwd: FRONTEND_DIR,
      url: "http://localhost:5173/masuk",
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
    },
  ],
});
