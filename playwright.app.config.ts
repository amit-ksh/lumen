import { defineConfig, devices } from "@playwright/test";

if (
  process.env.MEDIGUARD_E2E !== "true" ||
  !process.env.MEDIGUARD_E2E_CREDENTIALS
) {
  throw new Error(
    "Use python -m scripts.app_e2e to provision the isolated lab",
  );
}
export default defineConfig({
  testDir: "./tests/app",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:3100",
    trace: "off",
    screenshot: "off",
    video: "off",
  },
  projects: [
    {
      name: "desktop",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 1050 },
      },
    },
    {
      name: "mobile",
      use: { ...devices["iPhone 13"], defaultBrowserType: "chromium" },
    },
  ],
  webServer: {
    command:
      "pnpm --filter @mediguard/web exec next dev --hostname 127.0.0.1 --port 3100",
    url: "http://127.0.0.1:3100",
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
