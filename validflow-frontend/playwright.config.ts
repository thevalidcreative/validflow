import { defineConfig } from "@playwright/test";

/** Full-app tests: the built interface, the real engine, and real files in a temp folder. */
export default defineConfig({
  testDir: "e2e",
  workers: 1, // one engine, one folder
  timeout: 45_000,
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:5173",
    viewport: { width: 1160, height: 780 },
    trace: "retain-on-failure",
  },
  webServer: [
    { command: "node e2e/engine.mjs", url: "http://127.0.0.1:4455/status", reuseExistingServer: false },
    { command: "npm run build && npm run preview", url: "http://localhost:5173", reuseExistingServer: false,
      env: { VITE_VALIDFLOW_TOKEN: "e2e-token", VITE_BACKEND_URL: "http://127.0.0.1:4455" }, timeout: 120_000 },
  ],
});
