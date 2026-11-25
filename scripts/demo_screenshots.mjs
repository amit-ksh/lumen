// Captures one screenshot per scene of docs/demo-video-script.md into artifacts/demo/.
// Local lab only: reads the generated demo credentials, never prints them, uses synthetic data.
// Run from the worktree root after `mg.py seed-demo-scenario`:  node scripts/demo_screenshots.mjs
import { chromium } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";

const base = process.env.DEMO_WEB_ORIGIN ?? "http://127.0.0.1:3010";
const outDir = process.env.DEMO_OUT_DIR ?? "artifacts/demo";
const creds = JSON.parse(
  readFileSync("data/generated/local-demo/credentials.json", "utf8"),
);
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch();
const shots = [];
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function context() {
  // Reduced motion OFF (the default) and the 1440x900 recording size.
  return browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: "no-preference",
  });
}

async function settle(page, ms = 2200) {
  await pause(ms);
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
}

async function shot(page, name, options = {}) {
  await settle(page, options.wait);
  const path = `${outDir}/${name}.png`;
  await page.screenshot({ path, fullPage: options.full ?? false });
  shots.push(path);
  console.log("saved", path);
}

async function signIn(page, role) {
  await page.goto(base + "/");
  await page
    .getByRole("button", { name: /sign in/i })
    .first()
    .click();
  await page.getByLabel("Workspace", { exact: true }).fill("synthetic-lab");
  await page.getByLabel("Username", { exact: true }).fill(role);
  await page
    .getByLabel("Password", { exact: true })
    .fill(creds.passwords[role]);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("heading", { name: "Overview", exact: true }).waitFor();
}

const nav = (page, name) =>
  page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();

// Scene 1 and 2: landing and sign-in (signed out).
{
  const page = await (await context()).newPage();
  await page.goto(base + "/");
  await shot(page, "01-landing-top");
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await shot(page, "01-landing-boundaries", { wait: 800 });
  await page.evaluate(() => window.scrollTo(0, 0));
  // The sign-in form is on the landing page; focus it without submitting an empty form.
  await page.getByLabel("Username", { exact: true }).focus();
  await shot(page, "02-sign-in", { wait: 800 });
  await page.context().close();
}

// Analyst scenes: Overview, alerts, evidence, investigation.
{
  const page = await (await context()).newPage();
  await signIn(page, "analyst");
  await shot(page, "03-overview", { wait: 3500 });
  await shot(page, "03b-overview-full", { full: true, wait: 300 });
  await nav(page, "Alerts");
  await page
    .getByRole("region", { name: "Alert records", exact: true })
    .waitFor();
  await page
    .getByRole("region", { name: "Alert records", exact: true })
    .scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 200));
  await shot(page, "04-alerts-unified", { wait: 600 });
  const open = async (rule) => {
    await page
      .getByRole("combobox", { name: "Rule", exact: true })
      .selectOption(rule);
    await page
      .getByRole("button", { name: "Apply alerts filters", exact: true })
      .click();
    const table = page.getByRole("region", {
      name: "Alert records",
      exact: true,
    });
    await pause(800);
    await table
      .getByRole("button", { name: /Review alert/ })
      .first()
      .click();
    await page
      .getByRole("region", {
        name: /Original investigative evidence|evidence/i,
      })
      .first()
      .waitFor();
  };
  for (const [rule, name] of [
    ["NET-001", "05-alert-net-evidence"],
    ["DNS-001", "06-alert-dns"],
    ["ID-002", "07-alert-identity"],
  ]) {
    await nav(page, "Alerts");
    await open(rule);
    await shot(page, name);
  }
  await nav(page, "Incidents");
  await pause(1000);
  await shot(page, "08-incidents-list");
  await page
    .getByRole("button", { name: /Demo: DNS name outside the approved suffix/ })
    .first()
    .click();
  await shot(page, "09-investigation-detail", { full: true });
  await page.context().close();
}

// Administrator scenes.
{
  const page = await (await context()).newPage();
  await signIn(page, "admin");
  await nav(page, "Settings");
  await pause(1500);
  await shot(page, "10-settings-imports", { full: true });
  await page
    .getByRole("heading", { name: "Pending binding suggestions" })
    .scrollIntoViewIfNeeded();
  await shot(page, "10b-pending-suggestion", { wait: 600 });
  await nav(page, "Audit");
  await pause(1500);
  await shot(page, "11-audit-chain-anchor", { full: true });
  for (const [label, name] of [
    ["Sensors", "12-sensors"],
    ["Devices", "13-devices"],
    ["Baselines", "14-baselines"],
    ["Network events", "15-network-events"],
    ["Users", "16-users"],
  ]) {
    await nav(page, label);
    await shot(page, name);
  }
  // Capture segments: edit one once (a no-op when it already has revisions), then
  // open its revision history.
  await nav(page, "Capture segments");
  await page
    .getByRole("heading", { name: "Configured capture scopes" })
    .waitFor();
  await shot(page, "17-capture-segments");
  const segment = page.locator("article.segment-card").first();
  await segment.waitFor();
  if (await segment.getByText(/version 1$/).count()) {
    await segment.getByRole("button", { name: /^Edit segment / }).click();
    const dialog = page.getByRole("dialog");
    await dialog
      .getByLabel("Description", { exact: true })
      .fill(
        "Fictional lab bench segment (synthetic scope, coverage unverified)",
      );
    await dialog
      .getByRole("button", { name: "Save segment", exact: true })
      .click();
    await dialog.waitFor({ state: "detached" });
  }
  await segment.getByRole("button", { name: /^Revision history for / }).click();
  await segment
    .getByRole("region", { name: /^Revision history for / })
    .waitFor();
  await segment.scrollIntoViewIfNeeded();
  await shot(page, "17b-segment-revision-history", { wait: 800 });
  await page
    .getByRole("button", { name: "Account security", exact: true })
    .click();
  await shot(page, "19-account-security");
  await nav(page, "Overview");
  await shot(page, "18-overview-admin", { wait: 3000 });
  await page.context().close();
}

await browser.close();
console.log(`captured ${shots.length} screenshots`);
