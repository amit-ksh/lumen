import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Route, APIResponse } from "@playwright/test";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";
import { test, expect, actorFor, captureJson, type Page } from "./fixture";
import type {
  AuditPage,
  AuditRecord,
  AuditVerification,
} from "../../apps/web/src/components/audit-read.ts";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
async function fulfillJson(route: Route, response: APIResponse, body: unknown) {
  const headers = { ...response.headers() };
  delete headers["content-length"];
  delete headers["content-encoding"];
  await route.fulfill({ response, headers, json: body });
}
async function signIn(page: Page, role = "admin") {
  const actor = await actorFor(page, role);
  await page.bringToFront();
  await page.goto("/");
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  const status = page
    .waitForResponse(
      (response) => new URL(response.url()).pathname === "/api/v1/auth/login",
    )
    .then((response) => response.status());
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  expect(await status).toBe(200);
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function navigate(page: Page): Promise<AuditPage> {
  const response = await captureJson(
    page,
    "GET",
    (url) => url.pathname === "/api/v1/audit-events",
    () =>
      page
        .getByRole("navigation", { name: "Main navigation", exact: true })
        .getByRole("button", { name: "Audit", exact: true })
        .click(),
  );
  expect(response.status).toBe(200);
  await expect(
    page.getByRole("heading", { name: "Audit history", exact: true }),
  ).toBeVisible();
  const rows = response.body as AuditPage;
  await expect(
    page.getByRole("navigation", { name: "Audit events pages", exact: true }),
  ).toBeVisible();
  return rows;
}
async function run(page: Page): Promise<AuditVerification> {
  const response = await captureJson(
    page,
    "GET",
    (url) => url.pathname === "/api/v1/audit/verify",
    () => requestCheck(page),
  );
  expect(response.status).toBe(200);
  return response.body as AuditVerification;
}
async function requestCheck(page: Page) {
  await openCheck(page);
  const response = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/audit/verify",
  );
  await page
    .getByRole("button", { name: "Run local chain check", exact: true })
    .click();
  const checked = await response;
  expect(checked.status()).toBe(200);
  return checked;
}
const result = (page: Page) =>
  page.getByRole("status", { name: "Last requested local check", exact: true });
async function openCheck(page: Page) {
  const section = page.getByRole("region", {
    name: "Local audit verification",
    exact: true,
  });
  if (
    !(await section
      .getByRole("button", { name: "Run local chain check", exact: true })
      .isVisible())
  ) {
    await section.locator("summary").focus();
    await section.locator("summary").press("Enter");
  }
}
async function openFilters(page: Page) {
  const section = page.getByRole("region", {
    name: "Audit event filters",
    exact: true,
  });
  if (
    !(await section
      .getByLabel("Exact audit action", { exact: true })
      .isVisible())
  ) {
    await section.locator("summary").focus();
    await section.locator("summary").press("Enter");
  }
}
test.afterEach(async ({ page }) => {
  await page
    .locator('input[type="password"]')
    .evaluateAll((inputs) => {
      for (const input of inputs) (input as HTMLInputElement).value = "";
    })
    .catch(() => undefined);
});

test("administrator reviews real paginated audit actions, filters, details and bounded local checks", async ({
  page,
}, info) => {
  await signIn(page);
  let checks = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/v1/audit/verify") checks++;
  });
  const initial = await navigate(page);
  expect(initial.items).toHaveLength(20);
  expect(initial.next_cursor).toBeTruthy();
  expect(checks).toBe(0);
  await page
    .getByRole("heading", { name: "Audit history", exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath("audit-history-compact.png") });
  await openCheck(page);
  await expect(
    page.getByText("No local check requested for this bound in this session.", {
      exact: true,
    }),
  ).toBeVisible();
  const rows = page.getByRole("region", { name: "Audit events", exact: true });
  await rows
    .getByRole("button", {
      name: "Review audit sequence " + initial.items[0].sequence,
      exact: true,
    })
    .click();
  const details = page.getByRole("region", {
    name: "Audit event details",
    exact: true,
  });
  await expect(details).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Audit event", exact: true }),
  ).toBeFocused();
  await expect(
    details.getByText(initial.items[0].entry_hash, { exact: true }),
  ).toBeVisible();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.screenshot({
    path: info.outputPath("audit-event.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Back to audit history", exact: true })
    .click();
  await expect(rows).toBeVisible();
  const older = page
    .waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        url.pathname === "/api/v1/audit-events" && url.searchParams.has("after")
      );
    })
    .then((response) => response.json() as Promise<AuditPage>);
  await page
    .getByRole("button", { name: "Next page of audit events", exact: true })
    .click();
  const oldPage = await older;
  expect(
    BigInt(oldPage.items[0].sequence) < BigInt(initial.items.at(-1)!.sequence),
  ).toBe(true);
  await expect(
    page.getByRole("button", {
      name: "Previous page of audit events",
      exact: true,
    }),
  ).toBeEnabled();
  const identity = await page.request.get("/api/v1/auth/me");
  expect(identity.status()).toBe(200);
  const actor = (await identity.json()).user.id as string;
  const form = page.getByRole("region", {
    name: "Audit event filters",
    exact: true,
  });
  await openFilters(page);
  await form
    .getByLabel("Exact audit action", { exact: true })
    .fill("auth.login");
  await form.getByLabel("Exact resource type", { exact: true }).fill("session");
  await form
    .getByLabel("Actor reference", { exact: true })
    .fill(actor.toUpperCase());
  const filtered = page
    .waitForResponse(
      (response) =>
        new URL(response.url()).searchParams.get("action") === "auth.login",
    )
    .then((response) => response.json() as Promise<AuditPage>);
  await form
    .getByRole("button", { name: "Apply audit filters", exact: true })
    .click();
  const filteredPage = await filtered;
  expect(filteredPage.items.length).toBeGreaterThan(0);
  expect(
    filteredPage.items.every(
      (row) => row.actor_id === actor && row.action === "auth.login",
    ),
  ).toBe(true);
  await expect(
    page.getByRole("button", {
      name: "Previous page of audit events",
      exact: true,
    }),
  ).toBeDisabled();
  await rows
    .getByRole("button", {
      name: "Review audit sequence " + filteredPage.items[0].sequence,
      exact: true,
    })
    .click();
  await expect(details).toBeVisible();
  await page
    .getByRole("button", { name: "Back to audit history", exact: true })
    .click();
  await openFilters(page);
  await expect(
    form.getByLabel("Exact audit action", { exact: true }),
  ).toHaveValue("auth.login");
  await form
    .getByLabel("Resource reference", { exact: true })
    .fill(crypto.randomUUID());
  await form
    .getByRole("button", { name: "Apply audit filters", exact: true })
    .click();
  await expect(
    page.getByText("No audit events match these filters.", { exact: true }),
  ).toBeVisible();
  await form
    .getByRole("button", { name: "Clear audit filters", exact: true })
    .click();
  await expect(rows.getByRole("table")).toBeVisible();
  const checked = await run(page);
  expect(checked.status).toBe("verified");
  await expect(
    result(page).getByRole("heading", {
      name: "Local chain verified at the recorded head",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    result(page).getByText(checked.head_hash, { exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Maximum entries to check", { exact: true })
    .selectOption("1");
  await expect(result(page)).not.toBeVisible();
  const limited = await run(page);
  expect(limited.status).toBe("incomplete");
  expect(limited.checked_count).toBe(0);
  await expect(
    result(page).getByRole("heading", {
      name: "Local chain check incomplete",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    result(page).getByText("verification_limit", { exact: true }),
  ).toBeVisible();
  expect(checks).toBe(2);
  await page
    .getByRole("region", { name: "Local audit verification", exact: true })
    .screenshot({ path: info.outputPath("audit-check-panel.png") });
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page
    .getByRole("heading", { name: "Audit history", exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath("audit-history.png") });
});

test("unsupported action filters show validation without replacing the accepted page", async ({
  page,
}) => {
  await signIn(page);
  const first = await navigate(page);
  await openFilters(page);
  let reads = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/v1/audit-events") reads++;
  });
  await page
    .getByLabel("Exact audit action", { exact: true })
    .fill("unknown.action");
  await page
    .getByRole("button", { name: "Apply audit filters", exact: true })
    .click();
  await expect(
    page
      .getByRole("region", { name: "Audit event filters", exact: true })
      .getByRole("alert"),
  ).toContainText("supported recorded action/type");
  expect(reads).toBe(0);
  await expect(
    page.getByRole("button", {
      name: "Review audit sequence " + first.items[0].sequence,
      exact: true,
    }),
  ).toBeVisible();
});

test("wrong-tenant audit pages are hidden until an explicit fresh read", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  let attempts = 0;
  await page.route("**/api/v1/audit-events?*", async (route) => {
    attempts++;
    const response = await route.fetch();
    const body = (await response.json()) as AuditPage;
    body.items[0].tenant_id = crypto.randomUUID();
    expect(validators.response_audit_events_api_v1_audit_events_get(body)).toBe(
      true,
    );
    await fulfillJson(route, response, body);
  });
  await page
    .getByRole("button", { name: "Refresh audit page", exact: true })
    .click();
  const events = page.getByRole("region", {
    name: "Audit events",
    exact: true,
  });
  await expect(events.getByRole("alert")).toBeVisible();
  await expect(events.getByRole("table")).not.toBeVisible();
  expect(attempts).toBe(1);
  await page.unroute("**/api/v1/audit-events?*");
  await events.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(events.getByRole("table")).toBeVisible();
});

test("wrong-record detail responses cannot show another audit entry", async ({
  page,
}) => {
  await signIn(page);
  const first = await navigate(page);
  await page
    .getByRole("button", {
      name: "Review audit sequence " + first.items[0].sequence,
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("region", { name: "Audit event details", exact: true }),
  ).toBeVisible();
  let attempts = 0;
  await page.route(
    "**/api/v1/audit-events/" + first.items[0].id,
    async (route) => {
      attempts++;
      const response = await route.fetch();
      const body = (await response.json()) as AuditRecord;
      body.id = crypto.randomUUID();
      expect(
        validators.response_audit_event_detail_api_v1_audit_events__event_id__get(
          body,
        ),
      ).toBe(true);
      await fulfillJson(route, response, body);
    },
  );
  await page
    .getByRole("button", { name: "Refresh audit event", exact: true })
    .click();
  await expect(page.getByRole("main").getByRole("alert")).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Audit event details", exact: true }),
  ).not.toBeVisible();
  expect(attempts).toBe(1);
});

for (const corrupt of ["tenant", "head"] as const) {
  test(`schema-valid ${corrupt} mismatch cannot become a verification result`, async ({
    page,
  }) => {
    await signIn(page);
    await navigate(page);
    let attempts = 0;
    await page.route("**/api/v1/audit/verify?*", async (route) => {
      attempts++;
      const response = await route.fetch();
      const body = (await response.json()) as AuditVerification;
      if (corrupt === "tenant") body.tenant_id = crypto.randomUUID();
      else body.head_sequence = String(BigInt(body.head_sequence) + BigInt(1));
      expect(
        validators.response_audit_verification_api_v1_audit_verify_get(body),
      ).toBe(true);
      await fulfillJson(route, response, body);
    });
    await requestCheck(page);
    const verify = page.getByRole("region", {
      name: "Local audit verification",
      exact: true,
    });
    await expect(verify.getByRole("alert")).toBeVisible();
    await expect(result(page)).not.toBeVisible();
    expect(attempts).toBe(1);
    await page.unroute("**/api/v1/audit/verify?*");
    await verify
      .getByRole("button", { name: "Try again", exact: true })
      .click();
    await expect(
      result(page).getByRole("heading", {
        name: "Local chain verified at the recorded head",
        exact: true,
      }),
    ).toBeVisible();
  });
}

test("invalid response variants describe application audit inconsistency without a device compromise claim", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  await page.route("**/api/v1/audit/verify?*", async (route) => {
    const response = await route.fetch();
    const body = (await response.json()) as AuditVerification;
    const invalid = {
      ...body,
      status: "invalid",
      failure_code: "head_mismatch",
    };
    expect(
      validators.response_audit_verification_api_v1_audit_verify_get(invalid),
    ).toBe(true);
    await fulfillJson(route, response, invalid);
  });
  await requestCheck(page);
  await expect(
    result(page).getByRole("heading", {
      name: "Local chain check found an inconsistency",
      exact: true,
    }),
  ).toBeVisible();
  await expect(result(page)).toContainText(
    "does not establish a medical-device compromise",
  );
  await expect(
    result(page).getByText("head_mismatch", { exact: true }),
  ).toBeVisible();
});

test("a failed requested check hides the previous result and never retries automatically", async ({
  page,
}) => {
  await signIn(page);
  await navigate(page);
  await requestCheck(page);
  await expect(result(page)).toBeVisible();
  let attempts = 0;
  await page.route("**/api/v1/audit/verify?*", async (route) => {
    attempts++;
    await route.abort("failed");
  });
  await page
    .getByRole("button", { name: "Run local chain check", exact: true })
    .click();
  const verify = page.getByRole("region", {
    name: "Local audit verification",
    exact: true,
  });
  await expect(verify.getByRole("alert")).toBeVisible();
  await expect(result(page)).not.toBeVisible();
  expect(attempts).toBe(1);
  await page.unroute("**/api/v1/audit/verify?*");
  await verify.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(result(page)).toBeVisible();
});

test("viewer and analyst cannot browse or verify audit history", async ({
  page,
}) => {
  for (const role of ["viewer", "analyst"]) {
    await signIn(page, role);
    await expect(
      page
        .getByRole("navigation", { name: "Main navigation", exact: true })
        .getByRole("button", { name: "Audit", exact: true }),
    ).not.toBeVisible();
    for (const path of [
      "/api/v1/audit-events",
      "/api/v1/audit-events/" + crypto.randomUUID(),
      "/api/v1/audit/verify",
    ])
      expect((await page.request.get(path)).status()).toBe(403);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
  }
});

test("late local verification cannot restore audit history after cross-tab sign-out", async ({
  page,
  context,
}) => {
  await signIn(page);
  await navigate(page);
  await openCheck(page);
  let release!: () => void, entered!: () => void;
  const holding = new Promise<void>((resolve) => {
    release = resolve;
  });
  const ready = new Promise<void>((resolve) => {
    entered = resolve;
  });
  await page.route("**/api/v1/audit/verify?*", async (route) => {
    const response = await route.fetch();
    entered();
    await holding;
    await route.fulfill({ response }).catch(() => undefined);
  });
  await page
    .getByRole("button", { name: "Run local chain check", exact: true })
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
  await expect(
    page.getByRole("heading", { name: "Audit history", exact: true }),
  ).not.toBeVisible();
  await expect(result(page)).not.toBeVisible();
});
