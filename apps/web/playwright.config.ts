import { defineConfig, devices } from "@playwright/test";

// Expects the stack to be running with PROVIDER=fake, so results do not depend on a model.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: 0,
  reporter: [["list"]],
  // The smoothness test needs a quiet computer, so tests run one at a time.
  workers: 1,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
