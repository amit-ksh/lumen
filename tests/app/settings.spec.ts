import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { APIResponse, Route } from "@playwright/test";
import { openSignIn, test, expect, actorFor, type Page } from "./fixture";
import type { WorkspaceSettings } from "../../apps/web/src/components/workspace-settings-intent.ts";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const settingsUrl = "**/api/v1/settings";
const contextUrl = "**/api/v1/workspace/context";
async function signIn(page: Page, role = "admin") {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  const login = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/auth/login",
  );
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  expect((await login).status()).toBe(200);
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function read(page: Page): Promise<WorkspaceSettings> {
  const response = await page.request.get("/api/v1/settings");
  expect(response.status()).toBe(200);
  return response.json();
}
async function navigate(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Settings", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Settings", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Edit workspace label", exact: true }),
  ).toBeVisible();
}
async function review(page: Page, label: string) {
  await page
    .getByRole("button", { name: "Edit workspace label", exact: true })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Edit workspace label",
    exact: true,
  });
  await dialog
    .getByLabel("Workspace display label", { exact: true })
    .fill(label);
  await dialog
    .getByRole("button", { name: "Review label change", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", {
      name: "Review workspace label",
      exact: true,
    }),
  ).toBeVisible();
  return dialog;
}
async function approve(page: Page) {
  const dialog = page.getByRole("dialog", {
    name: "Edit workspace label",
    exact: true,
  });
  await dialog
    .getByLabel("I approve this workspace label.", { exact: true })
    .check();
  await dialog
    .getByRole("button", { name: "Approve workspace label", exact: true })
    .click();
}
async function fulfill(route: Route, response: APIResponse, body: unknown) {
  const headers = { ...response.headers() };
  delete headers["content-length"];
  delete headers["content-encoding"];
  await route.fulfill({ response, headers, json: body });
}
async function openAccount(page: Page) {
  await page.getByRole("button", { name: /Account: / }).click();
}
function workspaceLabel(page: Page) {
  return page.getByLabel("Workspace label", { exact: true });
}
async function accessible(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}
test.afterEach(async ({ page }) => {
  await page.locator('input[type="password"]').evaluateAll((nodes) => {
    for (const node of nodes) (node as HTMLInputElement).value = "";
  });
});

test("settings approval persists a safe workspace label, no-op provenance and accessible light review", async ({
  page,
}, info) => {
  await signIn(page);
  await navigate(page);
  const before = await read(page);
  const label = "Fictional <script>文書</script> " + "W".repeat(50);
  const dialog = await review(page, label);
  await expect(
    dialog.getByRole("heading", {
      name: "Review workspace label",
      exact: true,
    }),
  ).toBeFocused();
  await accessible(page);
  await dialog.screenshot({
    path: `artifacts/settings-ui-visuals/${info.project.name}-review.png`,
  });
  const consent = dialog.getByLabel("I approve this workspace label.", {
    exact: true,
  });
  await consent.focus();
  await consent.press("Space");
  await expect(consent).toBeChecked();
  await consent.press("Tab");
  await expect(
    dialog.getByRole("button", { name: "Cancel", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(
    dialog.getByRole("button", { name: "Edit draft", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(
    dialog.getByRole("button", {
      name: "Approve workspace label",
      exact: true,
    }),
  ).toBeFocused();
  await expect(
    dialog.getByRole("button", {
      name: "Approve workspace label",
      exact: true,
    }),
  ).toBeInViewport();
  await dialog.screenshot({
    path: `artifacts/settings-ui-visuals/${info.project.name}-controls.png`,
  });
  const written = page.waitForResponse(
    (response) =>
      response.request().method() === "PATCH" &&
      new URL(response.url()).pathname === "/api/v1/settings",
  );
  await approve(page);
  expect((await written).status()).toBe(200);
  await expect(dialog).toHaveCount(0);
  await expect(workspaceLabel(page)).toHaveText(label);
  const saved = await read(page);
  expect(saved.version).toBe(before.version + 1);
  expect(saved.origin).toBe("administrator_override");
  await expect(
    page.getByRole("region", {
      name: "Read-only application boundaries",
      exact: true,
    }),
  ).toContainText("Disabled pending review");
  expect(await page.locator("main script").count()).toBe(0);
  await review(page, label);
  await approve(page);
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  expect(await read(page)).toEqual(saved);
  await page.reload();
  await expect(workspaceLabel(page)).toHaveText(label);
  await navigate(page);
  await accessible(page);
  await page.screenshot({
    path: `artifacts/settings-ui-visuals/${info.project.name}-settings.png`,
    fullPage: true,
  });
  const audit = await page.request.get(
    "/api/v1/audit-events?action=settings.updated&limit=1",
  );
  expect(audit.status()).toBe(200);
  expect((await audit.json()).items[0].resource_type).toBe(
    "workspace_settings",
  );
});

test("viewer and analyst read minimal workspace context without settings authority", async ({
  page,
}) => {
  for (const role of ["viewer", "analyst"]) {
    await signIn(page, role);
    const response = await page.request.get("/api/v1/workspace/context");
    expect(response.status()).toBe(200);
    const value = await response.json();
    expect(Object.keys(value).sort()).toEqual([
      "boundaries",
      "display_label",
      "tenant_id",
    ]);
    await expect(workspaceLabel(page)).toHaveText(value.display_label);
    await expect(
      page
        .getByRole("navigation", { name: "Main navigation", exact: true })
        .getByRole("button", { name: "Settings", exact: true }),
    ).toHaveCount(0);
    expect((await page.request.get("/api/v1/settings")).status()).toBe(403);
    const identity = await (await page.request.get("/api/v1/auth/me")).json();
    expect(
      (
        await page.request.patch("/api/v1/settings", {
          headers: {
            Origin: "http://127.0.0.1:3100",
            "X-CSRF-Token": identity.csrf_token,
          },
          data: { version: 0, display_label: "Fictional forbidden" },
        })
      ).status(),
    ).toBe(403);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
    await expect(workspaceLabel(page)).toHaveCount(0);
  }
});

test("lost settings response requires current review without another mutation", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  const label = "Fictional lost response " + crypto.randomUUID();
  await review(page, label);
  let writes = 0;
  await page.route(settingsUrl, async (route) => {
    if (route.request().method() !== "PATCH") return route.continue();
    writes++;
    expect((await route.fetch()).status()).toBe(200);
    await route.abort("failed");
  });
  await approve(page);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("alert")).toContainText(
    "response was not confirmed",
  );
  await expect(
    dialog.getByRole("button", {
      name: "Approve workspace label",
      exact: true,
    }),
  ).toHaveCount(0);
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(workspaceLabel(page)).toHaveText(label);
  expect((await read(page)).display_label).toBe(label);
  expect(writes).toBe(1);
});

test("competing settings approval rejects the stale reviewed version", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  await review(page, "Fictional stale approval");
  let writes = 0;
  const competing = "Fictional competing " + crypto.randomUUID();
  await page.route(settingsUrl, async (route) => {
    if (route.request().method() !== "PATCH") return route.continue();
    writes++;
    const body = route.request().postDataJSON();
    expect(
      (
        await route.fetch({ postData: { ...body, display_label: competing } })
      ).status(),
    ).toBe(200);
    await route.continue();
  });
  await approve(page);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("alert")).toContainText(
    "change was not accepted",
  );
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(workspaceLabel(page)).toHaveText(competing);
  expect(writes).toBe(1);
});

for (const phase of ["acknowledgement", "readback"])
  test(`schema-valid wrong settings ${phase} cannot claim a different label`, async ({
    page,
  }) => {
    await signIn(page);
    await navigate(page);
    const label = "Fictional correct " + crypto.randomUUID();
    await review(page, label);
    let writes = 0,
      corrupted = false;
    await page.route(settingsUrl, async (route) => {
      if (route.request().method() === "PATCH") writes++;
      const response = await route.fetch();
      const wrongPhase =
        phase === "acknowledgement"
          ? route.request().method() === "PATCH"
          : route.request().method() === "GET";
      if (wrongPhase && !corrupted) {
        corrupted = true;
        const body = {
          ...(await response.json()),
          display_label: "Wrong untrusted acknowledgement",
        };
        expect(
          validators.response_workspace_settings_api_v1_settings_get(body),
        ).toBe(true);
        return fulfill(route, response, body);
      }
      return route.fulfill({ response });
    });
    await approve(page);
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByRole("alert")).toContainText(
      "response was not confirmed",
    );
    await expect(
      page.getByText("Wrong untrusted acknowledgement", { exact: true }),
    ).toHaveCount(0);
    await dialog
      .getByRole("button", { name: "Refresh and review", exact: true })
      .click();
    await expect(workspaceLabel(page)).toHaveText(label);
    expect(writes).toBe(1);
  });

test("failed current settings read cannot create an editor and explicit retry recovers", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  await page.route(settingsUrl, (route) =>
    route.fulfill({
      status: 503,
      json: { untrusted: "Hidden settings diagnostic" },
    }),
  );
  await page
    .getByRole("button", { name: "Edit workspace label", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(
    dialog.getByLabel("Workspace display label", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("Hidden settings diagnostic", { exact: true }),
  ).toHaveCount(0);
  await page.unroute(settingsUrl);
  await dialog.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(
    dialog.getByLabel("Workspace display label", { exact: true }),
  ).toBeVisible();
  await dialog
    .getByLabel("Workspace display label", { exact: true })
    .fill("Fictional unsent draft");
  await dialog.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Edit workspace label", exact: true }),
  ).toBeFocused();
});

test("failed context refresh hides the old shared label without inventing a fallback", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  await openAccount(page);
  await expect(workspaceLabel(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await page.route(contextUrl, (route) =>
    route.fulfill({
      status: 503,
      json: { untrusted: "Hidden context diagnostic" },
    }),
  );
  await page
    .getByRole("button", { name: "Refresh settings", exact: true })
    .click();
  await expect(workspaceLabel(page)).toHaveCount(0);
  await expect(
    page.getByLabel("Workspace context", { exact: true }),
  ).toContainText("Workspace label unavailable");
  await page.unroute(contextUrl);
  await openAccount(page);
  await page
    .getByRole("button", { name: "Refresh workspace context", exact: true })
    .click();
  await expect(workspaceLabel(page)).toHaveText(
    (await read(page)).display_label,
  );
});

test("foreign settings read is rejected before display or editor availability", async ({
  page,
}) => {
  await signIn(page);
  await page.route(settingsUrl, async (route) => {
    const response = await route.fetch();
    const body = {
      ...(await response.json()),
      tenant_id: crypto.randomUUID(),
      display_label: "Foreign workspace text",
    };
    expect(
      validators.response_workspace_settings_api_v1_settings_get(body),
    ).toBe(true);
    await fulfill(route, response, body);
  });
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Settings", exact: true })
    .click();
  await expect(
    page.getByRole("alert").filter({ hasText: "Information is unavailable" }),
  ).toBeVisible();
  await expect(
    page.getByText("Foreign workspace text", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Edit workspace label", exact: true }),
  ).toHaveCount(0);
});

test("late reviewed settings cannot restore a draft after cross-tab sign-out", async ({
  page,
  context,
}) => {
  await signIn(page);
  await navigate(page);
  let release!: () => void, entered!: () => void;
  const holding = new Promise<void>((resolve) => {
    release = resolve;
  });
  const ready = new Promise<void>((resolve) => {
    entered = resolve;
  });
  await page.route(settingsUrl, async (route) => {
    const response = await route.fetch();
    entered();
    await holding;
    await route.fulfill({ response }).catch(() => undefined);
  });
  await page
    .getByRole("button", { name: "Edit workspace label", exact: true })
    .click();
  await ready;
  const other = await context.newPage();
  try {
    await other.bringToFront();
    await other.goto("/");
    await expect(
      other.getByRole("heading", { name: "Overview", exact: true }),
    ).toBeVisible();
    await other.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      other.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
  } finally {
    release();
    await other.close();
  }
  await page.bringToFront();
  await expect(
    page.getByRole("heading", {
      name: "Sign in to your workspace",
      exact: true,
    }),
  ).toBeVisible();
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await expect(workspaceLabel(page)).toHaveCount(0);
});

test("settings panels flow into balanced columns with an even gap on wide screens", async ({
  page,
}, info) => {
  test.skip(
    info.project.name !== "desktop",
    "Two columns apply at 1100px and wider.",
  );
  await signIn(page);
  await navigate(page);
  const boxes = await page
    .locator(".bento-masonry > .panel")
    .evaluateAll((nodes) =>
      nodes.map((node) => {
        const box = node.getBoundingClientRect();
        return { left: Math.round(box.left), top: box.top, bottom: box.bottom };
      }),
    );
  const columns = new Map<number, typeof boxes>();
  for (const box of boxes)
    columns.set(box.left, [...(columns.get(box.left) ?? []), box]);
  expect(columns.size).toBe(2);
  for (const column of columns.values()) {
    column.sort((a, b) => a.top - b.top);
    for (let index = 1; index < column.length; index++)
      expect(
        Math.abs(column[index]!.top - column[index - 1]!.bottom - 16),
      ).toBeLessThanOrEqual(1);
  }
});
