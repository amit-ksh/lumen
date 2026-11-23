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
