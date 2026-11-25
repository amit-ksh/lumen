import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Route, APIResponse } from "@playwright/test";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";
import {
  openSignIn,
  test,
  expect,
  actorFor,
  captureJson,
  type Page,
} from "./fixture";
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
  await openSignIn(page);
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
function auditPageRequest(url: URL) {
  return (
    url.pathname === "/api/v1/audit-events" &&
    url.searchParams.get("limit") === "20"
  );
}
async function navigate(page: Page): Promise<AuditPage> {
  const response = await captureJson(page, "GET", auditPageRequest, () =>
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
type EpochPreview =
  Outputs["audit_epoch_preview_api_v1_audit_epoch_preview_get"];
const epochPreviewPath = "/api/v1/audit/epoch-preview";
const epochPanel = (page: Page) =>
  page.getByRole("region", { name: "Audit epoch preview", exact: true });
const epochResult = (page: Page) =>
  page.getByRole("status", { name: "Audit epoch preview result", exact: true });
const runEpoch = (page: Page) =>
  epochPanel(page).getByRole("button", {
    name: "Run read-only epoch preview",
    exact: true,
  });

async function openEpoch(page: Page) {
  const summary = epochPanel(page).locator("summary");
  await summary.focus();
  await summary.press("Enter");
  await expect(runEpoch(page)).toBeVisible();
}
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
  await page.route(auditPageRequest, async (route) => {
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
  await page.unroute(auditPageRequest);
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

test("administrator explicitly previews the bounded audit prefix and linked history", async ({
  page,
}, info) => {
  test.setTimeout(60_000);
  await signIn(page);
  const requested: {
    method: string;
    days: string | null;
    bound: string | null;
  }[] = [];
  const matches = (url: URL) => url.pathname === epochPreviewPath;
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (matches(url))
      requested.push({
        method: request.method(),
        days: url.searchParams.get("retention_days"),
        bound: url.searchParams.get("max_entries"),
      });
  });
  await navigate(page);
  await openEpoch(page);
  const panel = epochPanel(page);
  const age = panel.getByRole("spinbutton", {
    name: "Minimum entry age (days)",
    exact: true,
  });
  const run = runEpoch(page);
  const outcome = epochResult(page);
  await expect(age).toHaveValue("30");
  await expect(panel).toContainText("No epoch preview requested for this age.");
  await age.fill("3651");
  await run.click();
  await expect(panel.getByRole("alert")).toContainText("1 to 3650");
  await expect(age).toHaveAttribute("aria-invalid", "true");
  expect(requested).toEqual([]);

  await age.fill("1");
  const read = await captureJson(page, "GET", matches, () =>
    age.press("Enter"),
  );
  expect(read.status).toBe(200);
  const live = read.body as EpochPreview;
  expect(live).toMatchObject({
    retention_days: 1,
    verification: { status: "verified", max_entries: 10_000 },
    prefix: null,
    first_ineligible_sequence: "1",
  });
  await expect(outcome).toContainText("No age-eligible audit prefix");
  await expect(outcome.locator("time").first()).toHaveAttribute(
    "datetime",
    live.cutoff,
  );
  await expect(
    outcome.getByText(live.verification.head_hash, { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Refresh audit page", exact: true })
    .click();
  await expect(page.getByRole("table")).toBeVisible();
  expect(requested).toEqual([{ method: "GET", days: "1", bound: "10000" }]);

  const validSchema = (body: EpochPreview) =>
    expect(
      validators.response_audit_epoch_preview_api_v1_audit_epoch_preview_get(
        body,
      ),
    ).toBe(true);
  const wrongTenant: EpochPreview = {
    ...live,
    verification: { ...live.verification, tenant_id: crypto.randomUUID() },
  };
  validSchema(wrongTenant);
  await page.route(matches, (route) => route.fulfill({ json: wrongTenant }), {
    times: 1,
  });
  await run.click();
  await expect(panel.getByRole("alert")).toContainText(
    "preview is unavailable",
  );
  await expect(outcome).not.toBeVisible();
  expect(requested).toHaveLength(2);

  await page.route(matches, (route) => route.abort("failed"), { times: 1 });
  await run.click();
  await expect(panel.getByRole("alert")).toContainText(
    "service could not be reached",
  );
  await expect(outcome).not.toBeVisible();
  expect(requested).toHaveLength(3);

  const prefix = {
    through_sequence: "1",
    through_hash: "1".repeat(64),
    latest_occurred_at: live.cutoff,
    dependency_sha256: "2".repeat(64),
    dependencies: {
      investigation_history: 2,
      identity_retention_approvals: 0,
      device_erasures: 0,
      configuration_retention_approvals: 0,
      configuration_erasures: 0,
      positive_evidence_expiries: 0,
      positive_evidence_erasure_runs: 0,
      positive_erasure_chunks: 0,
      source_retention_events: 0,
      session_retention_events: 0,
      credential_retention_events: 0,
      heartbeat_retention_events: 0,
      saved_filter_retention_events: 0,
      investigation_hold_events: 0,
      investigation_retirement_events: 0,
    },
  };
  const variants: [EpochPreview, string, () => Promise<void>][] = [
    [
      {
        ...live,
        prefix,
        first_ineligible_sequence: "2",
        seal_plan_sha256: "3".repeat(64),
      },
      "Verified age-eligible audit prefix",
      async () => {
        await expect(
          outcome.getByText(prefix.through_hash, { exact: true }),
        ).toBeVisible();
        await expect(
          outcome
            .getByText("Investigation history records", { exact: true })
            .locator("xpath=following-sibling::dd"),
        ).toHaveText("2");
        await expect(
          outcome.getByText("Device removal receipts", { exact: true }),
        ).toHaveCount(0);
        await panel.screenshot({
          path: info.outputPath("audit-epoch-prefix.png"),
        });
        expect((await new AxeBuilder({ page }).analyze()).violations).toEqual(
          [],
        );
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth),
        ).toBeLessThanOrEqual(page.viewportSize()!.width);
      },
    ],
    [
      {
        ...live,
        first_ineligible_sequence: "2",
        seal_plan_sha256: "4".repeat(64),
        prefix: {
          ...prefix,
          dependencies: { ...prefix.dependencies, investigation_history: 0 },
        },
      },
      "Verified age-eligible audit prefix",
      async () => {
        await expect(
          outcome.getByText(
            "No linked history was found in the reviewed prefix.",
          ),
        ).toBeVisible();
      },
    ],
    [
      {
        ...live,
        first_ineligible_sequence: null,
        verification: {
          ...live.verification,
          status: "invalid",
          failure_code: "head_mismatch",
        },
      },
      "Audit chain integrity check failed",
      async () => {
        await expect(
          outcome.getByText("head_mismatch", { exact: true }),
        ).toBeVisible();
      },
    ],
    [
      {
        ...live,
        first_ineligible_sequence: null,
        verification: {
          ...live.verification,
          status: "incomplete",
          failure_code: "verification_limit",
          checked_count: 0,
          head_sequence: "10001",
        },
      },
      "Audit chain check incomplete",
      async () => {
        await expect(
          outcome.getByText("verification_limit", { exact: true }),
        ).toBeVisible();
      },
    ],
  ];
  for (const [body, heading, check] of variants) {
    validSchema(body);
    await page.route(matches, (route) => route.fulfill({ json: body }), {
      times: 1,
    });
    await run.click();
    await expect(
      outcome.getByRole("heading", { name: heading, exact: true }),
    ).toBeVisible();
    await check();
    await expect(outcome.getByRole("button")).toHaveCount(0);
  }
  expect(requested).toEqual(
    Array.from({ length: 7 }, () => ({
      method: "GET",
      days: "1",
      bound: "10000",
    })),
  );
  await age.fill("3650");
  await expect(outcome).not.toBeVisible();
  expect(requested).toHaveLength(7);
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
      epochPreviewPath + "?retention_days=30",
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

for (const read of [
  {
    label: "local verification",
    path: "/api/v1/audit/verify",
    open: openCheck,
    submit: (page: Page) =>
      page.getByRole("button", { name: "Run local chain check", exact: true }),
    result,
  },
  {
    label: "audit epoch preview",
    path: epochPreviewPath,
    open: openEpoch,
    submit: runEpoch,
    result: epochResult,
  },
]) {
  test(`late ${read.label} cannot restore audit history after cross-tab sign-out`, async ({
    page,
    context,
  }) => {
    await signIn(page);
    await navigate(page);
    await read.open(page);
    let release!: () => void, entered!: () => void;
    const holding = new Promise<void>((resolve) => {
      release = resolve;
    });
    const ready = new Promise<void>((resolve) => {
      entered = resolve;
    });
    await page.route(
      (url) => url.pathname === read.path,
      async (route) => {
        const response = await route.fetch();
        entered();
        await holding;
        await route.fulfill({ response }).catch(() => undefined);
      },
    );
    await read.submit(page).click();
    await ready;
    const other = await context.newPage();
    try {
      await other.bringToFront();
      await other.goto("/");
      await expect(
        other.getByRole("heading", { name: "Overview", exact: true }),
      ).toBeVisible();
      await other
        .getByRole("button", { name: "Sign out", exact: true })
        .click();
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
    await expect(read.result(page)).not.toBeVisible();
  });
}
