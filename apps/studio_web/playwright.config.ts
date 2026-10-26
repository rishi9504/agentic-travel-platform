import { defineConfig } from "@playwright/test";
import path from "node:path";
const root = path.resolve(import.meta.dirname, "../..");
const python =
  process.env.STUDIO_E2E_PYTHON ||
  path.join(
    root,
    ".venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60000,
  expect: { timeout: 15000 },
  use: {
    baseURL: "http://127.0.0.1:5178",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: python + " apps/studio_web/e2e/server.py",
      cwd: root,
      url: "http://127.0.0.1:8018/health",
      reuseExistingServer: false,
      timeout: 120000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5178 --strictPort",
      url: "http://127.0.0.1:5178",
      reuseExistingServer: false,
      timeout: 120000,
      env: {
        VITE_STUDIO_API_BASE_URL: "http://127.0.0.1:8018",
        VITE_ENABLE_DEV_AUTH: "true",
        VITE_DEV_AUTH_IDENTITIES: JSON.stringify([
          { label: "Browser admin", subject: "reviewer", token: "admin" },
          { label: "Browser consumer", subject: "consumer", token: "user" },
          { label: "Browser owner", subject: "builder", token: "owner" },
          { label: "Browser fresh owner", subject: "fresh", token: "fresh" },
        ]),
      },
    },
  ],
});
