import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { openSignIn, expect, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };

/** Signs in as an isolated actor of the role and waits for the Overview. */
export async function signInAs(
  page: Page,
  role: "admin" | "analyst" | "viewer",
) {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".overview-stats")).toBeVisible();
}

export function nav(page: Page) {
  return page.getByRole("navigation", { name: "Main navigation" });
}

export async function openPage(page: Page, name: string) {
  await nav(page)
    .getByRole("button", { name: new RegExp("^" + name) })
    .click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
}

/** Axe on the settled page in both colour schemes, plus no horizontal scroll. */
export async function expectAccessibleInBothThemes(page: Page) {
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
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
      colorScheme,
    ).toEqual([]);
  }
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.emulateMedia({ colorScheme: "light" });
}

/** Creates an owned manual investigation through the API and returns its title. */
export async function createManualCase(authority: {
  client: import("@playwright/test").APIRequestContext;
  csrf: string;
}) {
  const title = "Timeline " + crypto.randomUUID().slice(0, 8);
  const created = await authority.client.post("/api/v1/incidents", {
    headers: {
      Origin: "http://127.0.0.1:3100",
      "X-CSRF-Token": authority.csrf,
    },
    data: {
      operation_id: crypto.randomUUID(),
      title,
      summary: "Human review of fictional lab metadata only.",
    },
  });
  expect(created.status()).toBe(200);
  return title;
}

export async function openCase(page: Page, title: string) {
  await openPage(page, "Incidents");
  await page
    .getByRole("button", {
      name: "Review investigation: " + title,
      exact: true,
    })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
}
