import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { openSignIn, expect, test, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };

async function signIn(page: Page, role: string) {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function assertAccessible(page: Page) {
  // Entrance motion is finite; measure contrast on the settled page.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
  const report = await new AxeBuilder({ page }).analyze();
  expect(
    report.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test("overview bento is accessible and its chart table matches the summary", async ({
  page,
}) => {
  await signIn(page, "viewer");
  await expect(page.locator(".overview-stats")).toBeVisible();
  const summary = await page.evaluate(async () =>
    (
      await fetch("/api/v1/dashboard/summary", { credentials: "include" })
    ).json(),
  );
  const table = page.getByRole("table", {
    name: "Retained event identity at original observation",
  });
  await expect(table.getByRole("row")).toHaveCount(4);
  await expect(
    table.getByRole("row", { name: /Resolved/ }).getByRole("cell"),
  ).toHaveText(summary.events.resolved_identity);
  await expect(
    table.getByRole("row", { name: /Ambiguous/ }).getByRole("cell"),
  ).toHaveText(summary.events.ambiguous_identity);
  await expect(
    table.getByRole("row", { name: /Unknown/ }).getByRole("cell"),
  ).toHaveText(summary.events.unknown_identity);
  await expect(
    page.getByText("Heartbeat confirms receipt, not capture coverage."),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Recent alert signals" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Pause live time" }),
  ).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("button", { name: "Pause live time" }).click();
  await expect(
    page.getByRole("button", { name: "Pause live time" }),
  ).toHaveAttribute("aria-pressed", "true");
  await assertAccessible(page);
});

test("reduced motion shows final values and no movement", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page, "viewer");
  await expect(page.locator(".overview-stats")).toBeVisible();
  const state = await page.evaluate(() => ({
    translate: [...document.querySelectorAll(".bento > *")].map(
      (el) => getComputedStyle(el).translate,
    ),
    filter: [...document.querySelectorAll(".bento > *")].map(
      (el) => getComputedStyle(el).filter,
    ),
    counting: document.querySelectorAll(".metric-value.is-counting").length,
    overlay: [...document.querySelectorAll(".metric-value")].map(
      (el) => getComputedStyle(el, "::after").content,
    ),
    arcFinal: [...document.querySelectorAll(".arc")].map(
      (el) => getComputedStyle(el).strokeDasharray,
    ),
  }));
  expect(new Set(state.translate)).toEqual(new Set(["none"]));
  expect(new Set(state.filter)).toEqual(new Set(["none"]));
  expect(state.counting).toBe(0);
  expect(new Set(state.overlay)).toEqual(new Set(["none"]));
  for (const dash of state.arcFinal) expect(dash).not.toMatch(/^0px/);
});

test("zero retained records are never styled as safe and stay accessible", async ({
  page,
}) => {
  await page.route("**/api/v1/dashboard/summary", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    for (const group of [
      "alerts",
      "incidents",
      "inventory",
      "sensors",
      "events",
    ])
      for (const key of Object.keys(data[group]))
        if (
          typeof data[group][key] === "string" &&
          /^\d+$/.test(data[group][key])
        )
          data[group][key] = "0";
    await route.fulfill({ status: 200, json: data });
  });
  await signIn(page, "viewer");
  await expect(
    page.getByText("No retained alerts. Not evidence of complete visibility."),
  ).toBeVisible();
  await expect(
    page.getByText("No sensors registered: no visibility."),
  ).toBeVisible();
  await assertAccessible(page);
});

test("a failed summary read shows an accessible retry state", async ({
  page,
}) => {
  await page.route("**/api/v1/dashboard/summary", (route) =>
    route.fulfill({
      status: 500,
      contentType: "application/json",
      json: { error: { code: "internal_error", message: "unavailable" } },
    }),
  );
  await signIn(page, "viewer");
  await expect(
    page.getByRole("alert").filter({ hasText: "Information is unavailable" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await assertAccessible(page);
});

async function mockChangingReads(page: Page) {
  const counts = { summary: 0, alerts: 0 };
  await page.route("**/api/v1/dashboard/summary", async (route) => {
    counts.summary += 1;
    const response = await route.fetch();
    const data = await response.json();
    if (counts.summary > 1)
      data.sensors.latest_received_at = new Date(
        Date.parse(data.sensors.latest_received_at ?? "2026-01-01T00:00:00Z") +
          (counts.summary - 1) * 60_000,
      ).toISOString();
    await route.fulfill({ status: 200, json: data });
  });
  await page.route("**/api/v1/alerts?*", async (route) => {
    counts.alerts += 1;
    const response = await route.fetch();
    const data = await response.json();
    if (counts.alerts > 1 && data.items.length) {
      data.items = [
        {
          ...data.items[0],
          id: crypto.randomUUID(),
          title: "Synthetic newly recorded alert",
        },
        ...data.items.slice(0, 3),
      ];
    }
    await route.fulfill({ status: 200, json: data });
  });
  return counts;
}

test("a changed refetch pulses the heartbeat once, highlights the new alert and stops within 5s", async ({
  page,
}) => {
  await page.clock.install();
  const counts = await mockChangingReads(page);
  await signIn(page, "viewer");
  await expect(page.locator(".overview-stats")).toBeVisible();
  await expect(page.locator(".beat-ring")).toHaveCount(0);
  await expect(page.getByText("New since refresh")).toHaveCount(0);
  await page.clock.fastForward(61_000);
  await expect(page.locator(".beat-ring")).toHaveCount(1);
  await expect(page.getByText("New since refresh")).toBeVisible();
  await expect(page.locator("[data-live-region]")).toContainText("new alert");
  await page.clock.fastForward(5_000);
  await expect(page.locator(".beat-ring")).toHaveCount(0);
  // The chip stays as the persistent, non-motion cue.
  await expect(page.getByText("New since refresh")).toBeVisible();
  expect(counts.summary).toBeGreaterThan(1);
});

test("under reduced motion a changed refetch has no animated pulse or highlight", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.clock.install();
  await mockChangingReads(page);
  await signIn(page, "viewer");
  await expect(page.locator(".overview-stats")).toBeVisible();
  await page.clock.fastForward(61_000);
  await expect(page.getByText("New since refresh")).toBeVisible();
  const names = await page.evaluate(() =>
    [...document.querySelectorAll(".beat-ring, .row.is-new")].map(
      (el) => getComputedStyle(el).animationName,
    ),
  );
  expect(new Set(names)).toEqual(new Set(["none"]));
});

test("pausing live refresh stops the 60 second reads and resuming restores them", async ({
  page,
}) => {
  await page.clock.install();
  const counts = await mockChangingReads(page);
  await signIn(page, "viewer");
  await expect(page.locator(".overview-stats")).toBeVisible();
  const toggle = page.getByRole("button", { name: "Pause live refresh" });
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await toggle.click();
  const resume = page.getByRole("button", { name: "Resume live refresh" });
  await expect(resume).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText(/Data may be out of date/)).toBeVisible();
  const before = counts.summary;
  await page.clock.fastForward(130_000);
  expect(counts.summary).toBe(before);
  await resume.click();
  await page.clock.fastForward(61_000);
  await expect.poll(() => counts.summary).toBeGreaterThan(before);
  await assertAccessible(page);
});
