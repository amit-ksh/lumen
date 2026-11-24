import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { actorFor, openSignIn, test, expect, type Page } from "./fixture";

// F5: tenant profile and suspended-state screen. Local lab only; operator commands are CLI-only.
const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";

async function fillSignIn(page: Page, role: "admin" | "analyst" | "viewer") {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
}
async function signIn(page: Page, role: "admin" | "analyst" | "viewer") {
  await fillSignIn(page, role);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function accessible(page: Page) {
  // Landing entrance animations must finish before a contrast check.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}
const nav = (page: Page, name: string) =>
  page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true });

test("an administrator sees the tenant profile and renames only the display name", async ({
  page,
  authority,
}) => {
  const original = (await (await authority.client.get("/api/v1/tenant")).json())
    .display_name as string;
  const renamed = `Fictional lab ${Date.now().toString(36)}`;
  try {
    await signIn(page, "admin");
    await nav(page, "Settings").click();
    const panel = page.getByRole("region", {
      name: "Tenant profile",
      exact: true,
    });
    await expect(
      panel.getByRole("heading", { name: "Tenant profile", exact: true }),
    ).toBeVisible();
    await expect(
      panel.getByText(accounts.workspace, { exact: true }),
    ).toBeVisible();
    await expect(panel.getByText("Active", { exact: true })).toBeVisible();
    await expect(panel.getByText(/not available in the browser/)).toBeVisible();
    await accessible(page);

    await panel
      .getByRole("button", { name: "Edit tenant name", exact: true })
      .click();
    const input = panel.getByLabel("Tenant display name", { exact: true });
    await input.fill("   ");
    await panel
      .getByRole("button", { name: "Save tenant name", exact: true })
      .click();
    await expect(panel.getByRole("alert")).toContainText("readable characters");
    await input.fill(renamed);
    await panel
      .getByRole("button", { name: "Save tenant name", exact: true })
      .click();
    await expect(panel.getByRole("status")).toContainText("Tenant name saved");
    await expect(panel.getByText(renamed, { exact: true })).toBeVisible();
    await expect(
      panel.getByText(accounts.workspace, { exact: true }),
    ).toBeVisible();
    await accessible(page);
    // The server agrees and the workspace identifier did not change.
    const stored = await (await page.request.get("/api/v1/tenant")).json();
    expect(stored.display_name).toBe(renamed);
    expect(stored.slug).toBe(accounts.workspace);
    expect(stored.lifecycle_state).toBe("active");
  } finally {
    await authority.client.patch("/api/v1/tenant", {
      headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
      data: { display_name: original },
    });
  }
});

for (const role of ["analyst", "viewer"] as const)
  test(`${role}s read the profile through the API but cannot rename`, async ({
    page,
  }) => {
    await signIn(page, role);
    const profile = await page.request.get("/api/v1/tenant");
    expect(profile.status()).toBe(200);
    expect((await profile.json()).slug).toBe(accounts.workspace);
    const csrf = await page.evaluate(async () => {
      const response = await fetch("/api/v1/auth/me", { cache: "no-store" });
      return (await response.json()).csrf_token as string;
    });
    const denied = await page.request.patch("/api/v1/tenant", {
      headers: { Origin: origin, "X-CSRF-Token": csrf },
      data: { display_name: "Not allowed" },
    });
    expect(denied.status()).toBe(403);
    await expect(nav(page, "Settings")).toHaveCount(0);
  });

test("a suspended tenant gets a clear screen, no workspace data and a way back", async ({
  page,
}) => {
  // The server answer for a suspended tenant after valid credentials is 403 on sign-in.
  await page.route("**/api/v1/auth/login", (route) =>
    route.fulfill({
      status: 403,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "tenant_suspended",
          message: "This tenant is suspended",
        },
        request_id: "11111111-1111-4111-8111-111111111111",
      }),
    }),
  );
  await fillSignIn(page, "admin");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const heading = page.getByRole("heading", {
    name: "This workspace is suspended",
    exact: true,
  });
  await expect(heading).toBeVisible();
  await expect(heading).toBeFocused();
  await expect(
    page.getByRole("region", { name: "Workspace access" }).getByRole("alert"),
  ).toContainText("not a finding about any device");
  // No workspace navigation, no signed-in data, and no device-action advice.
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toHaveCount(0);
  await expect(
    page
      .getByRole("region", { name: "Workspace access" })
      .getByText(/disconnect|disable|remove|replace/i),
  ).toHaveCount(0);
  await accessible(page);
  await page
    .getByRole("button", { name: "Back to sign-in", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Sign in to your workspace",
      exact: true,
    }),
  ).toBeVisible();
  await accessible(page);
});
