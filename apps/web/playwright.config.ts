import { defineConfig, devices } from "@playwright/test";

const base = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 20_000 },
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 2,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: base ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  // Without a deployed address, start everything on this machine.
  webServer: base
    ? undefined
    : [
        {
          command: "uv run -q python -m tools.dev api",
          env: {
            DATABASE_URL: process.env.DATABASE_URL ?? "postgresql://localhost/countersign_dev",
          },
          cwd: "../..",
          url: "http://localhost:8000/ready",
          reuseExistingServer: !process.env.CI,
        },
        {
          command: "node_modules/.bin/next build && node_modules/.bin/next start -p 3000",
          url: "http://localhost:3000",
          reuseExistingServer: !process.env.CI,
          timeout: 120_000,
        },
      ],
});
