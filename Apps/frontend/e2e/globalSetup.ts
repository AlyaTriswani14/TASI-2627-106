import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const E2E_DIR = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = path.resolve(E2E_DIR, "..");
const APPS_DIR = path.resolve(FRONTEND_DIR, "..");
const BACKEND_DIR = path.resolve(APPS_DIR, "backend");

export function resolveSeedPassword(): string {
  if (process.env.SEED_DEMO_PASSWORD) return process.env.SEED_DEMO_PASSWORD;
  const envFile = path.join(APPS_DIR, ".env");
  if (fs.existsSync(envFile)) {
    for (const line of fs.readFileSync(envFile, "utf-8").split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) continue;
      const idx = trimmed.indexOf("=");
      if (idx === -1) continue;
      if (trimmed.slice(0, idx).trim() === "SEED_DEMO_PASSWORD") {
        const value = trimmed.slice(idx + 1).trim();
        if (value) {
          process.env.SEED_DEMO_PASSWORD = value;
          return value;
        }
      }
    }
  }
  throw new Error("SEED_DEMO_PASSWORD harus diatur di lingkungan atau Apps/.env.");
}

export function resolveUvBin(): string {
  if (process.env.UV_BIN) return process.env.UV_BIN;
  if (process.platform === "win32") {
    const localWinGet = path.join(
      process.env.LOCALAPPDATA ?? "",
      "Microsoft",
      "WinGet",
      "Packages",
      "astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe",
      "uv.exe",
    );
    if (fs.existsSync(localWinGet)) return localWinGet;
  }
  return "uv";
}

/** Seed ulang data sintetis (dipakai globalSetup dan uji impor per proyek, T107). */
export function resetSeed() {
  const password = resolveSeedPassword();
  const uv = resolveUvBin();
  execFileSync(uv, ["run", "python", "-m", "app.seed", "--reset"], {
    cwd: BACKEND_DIR,
    env: { ...process.env, SEED_DEMO_PASSWORD: password },
    stdio: "inherit",
  });
}

export default function globalSetup() {
  resetSeed();
}
