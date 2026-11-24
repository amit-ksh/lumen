import { readFileSync } from "node:fs";
import type { APIResponse, Route } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import {
  openSignIn,
  settleAnimations,
  test,
  expect,
  actorFor,
  type Page,
} from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
async function signIn(
  page: Page,
  role: "admin" | "analyst" | "viewer" = "analyst",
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
}
async function navigate(page: Page, name: string) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
}

test("private event filter saves applied zero-port predicates and survives reload", async ({
  page,
}, info) => {
  await signIn(page);
  await navigate(page, "Network events");
  const panel = page.getByRole("region", {
    name: "Saved filters",
    exact: true,
  });
  await expect(panel).toBeVisible();
  await page
    .getByText("Endpoint, original-time and reference filters", { exact: true })
    .click();
  await page.getByLabel("Origin port", { exact: true }).fill("0");
  await page
    .getByRole("button", { name: "Apply event filters", exact: true })
    .click();
  await panel.getByText("Save or manage a filter", { exact: true }).click();
  await panel
    .getByLabel("Filter name", { exact: true })
    .fill("Fictional zero port");
  await panel
    .getByRole("button", { name: "Save as new filter", exact: true })
    .click();
  await expect(panel.getByRole("status")).toContainText(
    "Saved filter confirmed",
  );
  await page.reload();
  await navigate(page, "Network events");

  await expect(
    page.getByRole("option", { name: "Fictional zero port", exact: true }),
  ).toHaveCount(1);

  await panel
    .getByRole("combobox", { name: "Saved events filter", exact: true })
    .selectOption({ label: "Fictional zero port" });
  await panel
    .getByRole("button", { name: "Apply saved filter", exact: true })
    .click();
  await expect(page.getByLabel("Origin port", { exact: true })).toHaveValue(
    "0",
  );
  await settleAnimations(page);
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map(({ id }) => id)).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await panel.screenshot({
    path: `artifacts/checkpoint98-events-${info.project.name}.png`,
  });
});

function panel(page: Page) {
  return page.getByRole("region", { name: "Saved filters", exact: true });
}
async function manager(page: Page) {
  const area = panel(page);
  if ((await area.locator("details").getAttribute("open")) === null)
    await area.getByText("Save or manage a filter", { exact: true }).click();
  return area;
}
async function save(page: Page, name: string) {
  const area = await manager(page);
  await area.getByLabel("Filter name", { exact: true }).fill(name);
  await area
    .getByRole("button", { name: "Save as new filter", exact: true })
    .click();
  await expect(area.getByRole("status")).toContainText(
    "Saved filter confirmed",
  );
}
async function choose(page: Page, resource: string, name: string) {
  await panel(page)
    .getByRole("combobox", { name: `Saved ${resource} filter`, exact: true })
    .selectOption({ label: name });
}
async function fulfill(route: Route, response: APIResponse, body: unknown) {
  const headers = { ...response.headers() };
  delete headers["content-length"];
  delete headers["content-encoding"];
  await route.fulfill({ response, headers, json: body });
}
for (const resource of ["alerts", "incidents"] as const)
  test(
    "viewer privately saves, applies, replaces and deletes " +
      resource +
      " predicates",
    async ({ page }, info) => {
      await signIn(page, "viewer");
      await navigate(page, resource === "alerts" ? "Alerts" : "Incidents");
      await page
        .getByRole("combobox", { name: "Record type", exact: true })
        .selectOption(resource === "alerts" ? "sensor" : "manual");
      await page
        .getByRole("button", { name: `Apply ${resource} filters`, exact: true })
        .click();
      await save(page, "Fictional private " + resource);
      await choose(page, resource, "Fictional private " + resource);
      await panel(page)
        .getByRole("button", { name: "Apply saved filter", exact: true })
        .click();
      await expect(
        page.getByRole("combobox", { name: "Record type", exact: true }),
      ).toHaveValue(resource === "alerts" ? "sensor" : "manual");
      await page
        .getByRole("combobox", { name: "Record type", exact: true })
        .selectOption("");
      await page
        .getByRole("button", { name: `Apply ${resource} filters`, exact: true })
        .click();
      await choose(page, resource, "Fictional private " + resource);
      await manager(page);
      await panel(page)
        .getByLabel("Filter name", { exact: true })
        .fill("Reviewed private " + resource);
      await panel(page)
        .getByRole("button", { name: "Replace saved filter", exact: true })
        .click();
      await expect(
        panel(page).getByRole("option", {
          name: "Reviewed private " + resource,
          exact: true,
        }),
      ).toHaveCount(1);
      await choose(page, resource, "Reviewed private " + resource);
      await panel(page)
        .getByRole("button", { name: "Apply saved filter", exact: true })
        .click();
      await expect(
        page.getByRole("combobox", { name: "Record type", exact: true }),
      ).toHaveValue("");
      await choose(page, resource, "Reviewed private " + resource);
      await manager(page);
      await panel(page).screenshot({
        path: `artifacts/checkpoint98-${resource}-${info.project.name}.png`,
      });
      await panel(page)
        .getByRole("button", { name: "Delete saved filter", exact: true })
        .click();
      await expect(
        panel(page).getByRole("button", {
          name: "Confirm filter deletion",
          exact: true,
        }),
      ).toBeVisible();
      await panel(page)
        .getByRole("button", { name: "Keep saved filter", exact: true })
        .click();
      await expect(
        panel(page).getByRole("button", {
          name: "Confirm filter deletion",
          exact: true,
        }),
      ).toHaveCount(0);
      await panel(page)
        .getByRole("button", { name: "Delete saved filter", exact: true })
        .click();
      await panel(page)
        .getByRole("button", { name: "Confirm filter deletion", exact: true })
        .click();
      await expect(panel(page).getByRole("status")).toContainText(
        "Saved filter deletion confirmed",
      );
      await expect(
        panel(page).getByRole("option", {
          name: "Reviewed private " + resource,
          exact: true,
        }),
      ).toHaveCount(0);
      const results = await new AxeBuilder({ page }).analyze();
      expect(results.violations.map(({ id }) => id)).toEqual([]);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
    },
  );

test("save excludes unapplied draft fields and renders an untrusted name as text", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  await page
    .getByText("Endpoint, original-time and reference filters", { exact: true })
    .click();
  await page.getByLabel("Origin port", { exact: true }).fill("23");
  const request = page.waitForRequest(
    (r) =>
      new URL(r.url()).pathname === "/api/v1/saved-filters" &&
      r.method() === "POST",
  );
  const name = "<svg onload=globalThis.untrustedSavedName=1>";
  await save(page, name);
  expect((await request).postDataJSON().selection).toEqual({
    resource: "events",
    filters: {},
  });
  await expect(
    panel(page).getByRole("option", { name, exact: true }),
  ).toHaveCount(1);
  expect(
    await page.evaluate(() => Reflect.get(globalThis, "untrustedSavedName")),
  ).toBeUndefined();
});

test("lost create acknowledgement requires explicit list review and never resubmits", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  let writes = 0;
  await page.route("**/api/v1/saved-filters", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    writes++;
    await route.fetch();
    await route.abort("failed");
  });
  const area = await manager(page);
  await area
    .getByLabel("Filter name", { exact: true })
    .fill("Uncertain private view");
  await area
    .getByRole("button", { name: "Save as new filter", exact: true })
    .click();
  await expect(area.getByRole("alert")).toContainText(
    "Refresh saved filters and review",
  );
  await expect(
    area.getByRole("button", { name: "Save as new filter", exact: true }),
  ).toBeDisabled();
  expect(writes).toBe(1);
  await page
    .getByRole("combobox", { name: "Transport", exact: true })
    .selectOption("tcp");
  await page
    .getByRole("button", { name: "Apply event filters", exact: true })
    .click();
  await manager(page);
  await expect(
    area.getByRole("button", { name: "Save as new filter", exact: true }),
  ).toBeDisabled();
  await expect(area.getByRole("alert")).toContainText(
    "Refresh saved filters and review",
  );
  let rejectRefresh = true;
  await page.route("**/api/v1/saved-filters?resource=events", async (route) => {
    if (!rejectRefresh) return route.continue();
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      json: {
        error: { code: "unavailable", message: "Service is unavailable" },
        request_id: crypto.randomUUID(),
      },
    });
  });
  await area
    .getByRole("button", { name: "Refresh saved filters", exact: true })
    .click();
  await expect(
    area.getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    area.getByRole("button", { name: "Save as new filter", exact: true }),
  ).toHaveCount(0);
  await expect(
    area.getByText(
      "Refresh saved filters and review the current list before another attempt. No change is retried automatically.",
      { exact: true },
    ),
  ).toBeVisible();
  rejectRefresh = false;
  await area
    .getByRole("button", { name: "Refresh saved filters", exact: true })
    .click();
  await expect(
    area.getByRole("option", { name: "Uncertain private view", exact: true }),
  ).toHaveCount(1);
  await expect(area.getByRole("alert")).toHaveCount(0);
  expect(writes).toBe(1);
});

test("wrong owned create receipt cannot claim a successful save", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  let writes = 0;
  await page.route("**/api/v1/saved-filters", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    writes++;
    const response = await route.fetch();
    const body = await response.json();
    body.owner_id = crypto.randomUUID();
    await fulfill(route, response, body);
  });
  const area = await manager(page);
  await area
    .getByLabel("Filter name", { exact: true })
    .fill("Actual owned preference");
  await area
    .getByRole("button", { name: "Save as new filter", exact: true })
    .click();
  await expect(area.getByRole("alert")).toContainText(
    "result was not confirmed",
  );
  await expect(area.getByRole("status")).not.toContainText(
    "Saved filter confirmed",
  );
  expect(writes).toBe(1);
  await area
    .getByRole("button", { name: "Refresh saved filters", exact: true })
    .click();
  await expect(
    area.getByRole("option", { name: "Actual owned preference", exact: true }),
  ).toHaveCount(1);
});

test("foreign-owner list is hidden before exposing saved predicates", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  await save(page, "Private record to hide");
  await page.route("**/api/v1/saved-filters?resource=events", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.items[0].owner_id = crypto.randomUUID();
    await fulfill(route, response, body);
  });
  await panel(page)
    .getByRole("button", { name: "Refresh saved filters", exact: true })
    .click();
  await expect(panel(page).getByRole("alert")).toContainText(
    "Information is unavailable",
  );
  await expect(panel(page).getByRole("combobox")).toHaveCount(0);
  await expect(
    panel(page).getByText("Private record to hide", { exact: true }),
  ).toHaveCount(0);
});

test("stale private selection cannot apply a newer predicate without review", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  await save(page, "Fictional original preference");
  await choose(page, "events", "Fictional original preference");
  const selected = await panel(page)
    .getByRole("combobox", { name: "Saved events filter", exact: true })
    .inputValue();
  const current = await page.request.get("/api/v1/auth/me");
  const info = await current.json();
  const changed = await page.request.patch(
    "/api/v1/saved-filters/" + selected,
    {
      headers: {
        Origin: "http://127.0.0.1:3100",
        "X-CSRF-Token": info.csrf_token,
      },
      data: {
        version: 1,
        name: "Fictional competing preference",
        selection: { resource: "events", filters: { origin_port: 23 } },
      },
    },
  );
  expect(changed.status()).toBe(200);
  await panel(page)
    .getByRole("button", { name: "Apply saved filter", exact: true })
    .click();
  await expect(panel(page).getByRole("alert")).toContainText(
    "Refresh saved filters and review",
  );
  await expect(page.getByLabel("Origin port", { exact: true })).toHaveValue("");
});

test("pending creation cannot acknowledge into another resource after navigation", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  let writes = 0;
  let release!: () => void, started!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve)),
    seen = new Promise<void>((resolve) => (started = resolve));
  await page.route("**/api/v1/saved-filters", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    writes++;
    const response = await route.fetch();
    started();
    await held;
    await route.fulfill({ response }).catch(() => undefined);
  });
  try {
    const area = await manager(page);
    await area
      .getByLabel("Filter name", { exact: true })
      .fill("Late event preference");
    await area
      .getByRole("button", { name: "Save as new filter", exact: true })
      .evaluate((element) => {
        (element as HTMLButtonElement).click();
        (element as HTMLButtonElement).click();
      });
    await seen;
    expect(writes).toBe(1);
    await expect(
      area.getByRole("button", { name: "Save as new filter", exact: true }),
    ).toBeDisabled();
    await navigate(page, "Alerts");
    release();
    await expect(
      panel(page).getByRole("combobox", {
        name: "Saved alerts filter",
        exact: true,
      }),
    ).toBeVisible();
    await expect(panel(page).getByRole("status")).not.toContainText(
      "Saved filter confirmed",
    );
    await expect(
      panel(page).getByRole("option", {
        name: "Late event preference",
        exact: true,
      }),
    ).toHaveCount(0);
  } finally {
    release();
  }
});
test("pending creation cannot acknowledge after sign-out", async ({ page }) => {
  await signIn(page);
  await navigate(page, "Network events");
  let writes = 0;
  let release!: () => void, started!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve)),
    seen = new Promise<void>((resolve) => (started = resolve));
  await page.route("**/api/v1/saved-filters", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    writes++;
    const response = await route.fetch();
    started();
    await held;
    await route.fulfill({ response }).catch(() => undefined);
  });
  try {
    const area = await manager(page);
    await area
      .getByLabel("Filter name", { exact: true })
      .fill("Late event preference");
    await area
      .getByRole("button", { name: "Save as new filter", exact: true })
      .evaluate((element) => {
        (element as HTMLButtonElement).click();
        (element as HTMLButtonElement).click();
      });
    await seen;
    expect(writes).toBe(1);
    await expect(
      area.getByRole("button", { name: "Save as new filter", exact: true }),
    ).toBeDisabled();
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Sign in", exact: true }),
    ).toBeVisible();
    release();
    await expect(
      page.getByRole("region", { name: "Saved filters", exact: true }),
    ).toHaveCount(0);
  } finally {
    release();
  }
});

test("keyboard saves a normalized Unicode name with visible light-theme controls", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page, "Network events");
  const area = await manager(page);
  await area
    .getByLabel("Filter name", { exact: true })
    .fill("\uFEFFCafe\u0301 synthetic view\u00a0");
  await area
    .getByRole("button", { name: "Save as new filter", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  await expect(area.getByRole("status")).toContainText(
    "Saved filter confirmed.",
  );
  expect(await area.locator("select option").allTextContents()).toContain(
    "\uFEFFCaf\u00e9 synthetic view",
  );
  await expect(area.getByRole("status")).toBeFocused();
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map(({ id }) => id)).toEqual([]);
});
