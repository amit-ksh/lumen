import { openSignIn, expect, test, actorFor, type Page } from "./fixture";
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { components } from "../../apps/web/src/lib/api/generated/schema.d.ts";

type IntactDevice = components["schemas"]["DeviceView"];

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  passwords: Record<string, string>;
  configuration_retention_scenarios?: boolean;
};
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
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Devices", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Devices", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Review DEV-PM-01" }),
  ).toBeVisible();
}
test("viewer reviews real inventory, baseline history and sensor visibility", async ({
  page,
}) => {
  await signIn(page, "viewer");
  await expect(
    page.getByRole("button", { name: "Register device" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Review DEV-PM-01" }).click();
  await expect(
    page.getByText("Review device identity dependencies", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page
      .locator(".history-item")
      .filter({ hasText: "v1 · active" })
      .getByText("Configured identity confidence:"),
  ).toContainText("high");
  await page
    .getByRole("button", { name: "Review baseline in this segment" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Approved peers · 2" }),
  ).toBeVisible();
  await page.getByText("Approval history", { exact: true }).click();
  await page.getByRole("button", { name: /Version 1 · active/ }).click();
  await expect(
    page.getByRole("heading", {
      name: "Historical approved configuration · v1",
    }),
  ).toBeVisible();
  await expect(
    page.getByText(/Review (mapping|baseline) revision v1 retention/),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Sensors", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Replay Sensor 01" }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("article")
      .filter({
        has: page.getByRole("heading", {
          name: "Replay Sensor 01",
          exact: true,
        }),
      })
      .getByText("Stale contact", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await expect(page.getByText("Replay Sensor 01", { exact: true })).toHaveCount(
    0,
  );
});
test("administrator reviews historical configuration retention", async ({
  page,
}) => {
  const retentionPath = "**/api/v1/retention-configuration-revisions/**";
  let reads = 0;
  await page.route(retentionPath, async (route) => {
    expect(route.request().method()).toBe("GET");
    const readNumber = ++reads;
    if (readNumber > 2) return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const review = await response.json();
    await route.fulfill({
      response,
      json:
        readNumber === 1
          ? { ...review, parent_id: "40000000-0000-4000-8000-000000000000" }
          : {
              ...review,
              timing: { ...review.timing, review_sha256: "a".repeat(64) },
            },
    });
  });

  await signIn(page, "admin");
  await page.getByRole("button", { name: "Review DEV-PM-01" }).click();
  const mapping = page.getByText("Review mapping revision v1 retention", {
    exact: true,
  });
  await mapping.focus();
  await page.keyboard.press("Enter");
  const problem = page
    .getByRole("alert")
    .filter({ hasText: "Information is unavailable" });
  await expect(problem).toBeVisible();
  await problem.getByRole("button", { name: "Try again" }).click();
  await expect(problem).toBeVisible();
  await problem.getByRole("button", { name: "Try again" }).click();
  const mappingReview = page.getByRole("region", {
    name: "mapping revision v1 retention review",
  });
  await expect(
    mappingReview.getByText("Stored identity candidate", { exact: true }),
  ).toBeVisible();
  await expect(
    mappingReview.getByText("Present", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    mappingReview.getByText("Truncated identity evidence", { exact: true }),
  ).toBeVisible();
  await expect(mappingReview.locator(".retention-heading svg")).toHaveCSS(
    "width",
    "36px",
  );

  await page
    .getByRole("button", { name: "Review baseline in this segment" })
    .click();
  await page.getByText("Approval history", { exact: true }).click();
  await page.getByRole("button", { name: /Version 1 · active/ }).click();
  const baseline = page.getByText("Review baseline revision v1 retention", {
    exact: true,
  });
  await baseline.focus();
  await page.keyboard.press("Enter");
  const baselineReview = page.getByRole("region", {
    name: "baseline revision v1 retention review",
  });
  await expect(
    baselineReview.getByText("Source-time selection window", { exact: true }),
  ).toBeVisible();
  await expect(
    baselineReview.getByText("Reviewed fixture time ranges that overlap", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    baselineReview.getByText("Present", { exact: true }),
  ).toBeVisible();
  await expect(
    baselineReview.getByText("Stored identity candidate", { exact: true }),
  ).toHaveCount(0);
  expect(reads).toBeGreaterThanOrEqual(4);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});

test("administrator records and recovers exact configuration retention approval", async ({
  page,
}, testInfo) => {
  test.skip(
    !accounts.configuration_retention_scenarios,
    "Use the owned --configuration-retention-scenarios lab.",
  );
  test.setTimeout(60_000);
  const tag = "CFG-" + testInfo.project.name.toUpperCase();
  const operations: Array<{ kind: "mapping" | "baseline"; id: string }> = [];
  await page.route(
    "**/api/v1/retention-configuration-revisions/**/approval",
    async (route) => {
      const request = route.request();
      expect(request.method()).toBe("POST");
      const payload = request.postDataJSON();
      expect(payload.confirm_approval).toBe(true);
      expect(payload.policy_version).toBe(1);
      expect(payload.review_sha256).toMatch(/^[0-9a-f]{64}$/);
      const kind = new URL(request.url()).pathname.split("/").at(-3);
      if (kind !== "mapping" && kind !== "baseline")
        throw new Error("Unexpected revision kind");
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const stored = await response.json();
      expect(stored.kind).toBe(kind);
      expect(stored.id).toBe(payload.operation_id);
      operations.push({ kind, id: stored.id });
      if (kind === "mapping") return route.abort("failed");
      await route.fulfill({ response });
    },
  );

  async function openRevision(kind: "mapping" | "baseline") {
    if (kind === "baseline") {
      await page
        .getByRole("button", { name: "Review baseline in this segment" })
        .click();
      await page.getByText("Approval history", { exact: true }).click();
      await page.getByRole("button", { name: /Version 1 · active/ }).click();
    }
    const summary = page.getByText(
      "Review " + kind + " revision v1 retention",
      {
        exact: true,
      },
    );
    await summary.focus();
    await summary.press("Enter");
    const review = summary.locator("..");
    await expect(
      review.getByText("Retention period has elapsed"),
    ).toBeVisible();
    return review;
  }

  await signIn(page, "admin");
  await page.getByRole("button", { name: "Review " + tag }).click();
  for (const kind of ["mapping", "baseline"] as const) {
    const review = await openRevision(kind);
    const opener = review.getByRole("button", {
      name: "Review retention approval",
    });
    const title = "Approve retention for " + kind + " revision v1";
    const dialog = page.getByRole("dialog", { name: title });
    await opener.focus();
    await opener.press("Enter");
    await expect(dialog.getByRole("heading", { name: title })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(opener).toBeFocused();
    await opener.press("Enter");

    const checkbox = dialog.getByRole("checkbox", {
      name: "I approve retention for this exact revision.",
    });
    const confirm = dialog.getByRole("button", {
      name: "Record configuration approval",
    });
    const priorWrites = operations.length;
    await confirm.click();
    await expect(checkbox).toBeFocused();
    expect(operations).toHaveLength(priorWrites);
    await checkbox.check();
    await confirm.click();
    if (kind === "mapping") {
      await dialog.getByRole("button", { name: "Refresh and review" }).click();
    }
    const receipt = review.getByRole("group", {
      name: kind + " revision v1 approval receipt",
    });
    await expect(receipt.getByRole("status")).toHaveText(
      "Configuration retention approval recorded.",
    );
    await expect(receipt).toBeFocused();
    const operation = operations.at(-1)!;
    expect(operation.kind).toBe(kind);
    await expect(
      receipt.getByText(operation.id, { exact: true }),
    ).toBeVisible();
    await expect(opener).toHaveCount(0);
  }

  expect(operations.map(({ kind }) => kind)).toEqual(["mapping", "baseline"]);
  await page.reload();
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Devices", exact: true })
    .click();
  await page.getByRole("button", { name: "Review " + tag }).click();
  for (const { kind, id } of operations) {
    const review = await openRevision(kind);
    const receipt = review.getByRole("group", {
      name: kind + " revision v1 approval receipt",
    });
    await expect(receipt.getByText(id, { exact: true })).toBeVisible();
    await expect(
      review.getByRole("button", { name: "Review retention approval" }),
    ).toHaveCount(0);
  }
  expect(operations).toHaveLength(2);

  const removals: Array<{ kind: "mapping" | "baseline"; id: string }> = [];
  await page.route(
    "**/api/v1/retention-configuration-approvals/**/erasure",
    async (route) => {
      if (route.request().method() === "GET") return route.continue();
      const requested = route.request().postDataJSON();
      expect(requested.confirm_erasure).toBe(true);
      expect(requested.plan_sha256).toMatch(/^[0-9a-f]{64}$/);
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const stored = await response.json();
      expect(stored.id).toBe(requested.operation_id);
      expect(stored.plan_sha256).toBe(requested.plan_sha256);
      removals.push({ kind: stored.kind, id: stored.id });
      if (stored.kind === "mapping") return route.abort("failed");
      await route.fulfill({ response });
    },
  );
  for (const kind of ["mapping", "baseline"] as const) {
    const review = page
      .getByText("Review " + kind + " revision v1 retention", { exact: true })
      .locator("..");
    await review
      .getByRole("button", { name: "Review configuration removal" })
      .click();
    const openConfirmation = review.getByRole("button", {
      name: "Confirm removal",
    });
    await openConfirmation.click();
    const title = "Remove " + kind + " revision v1 content";
    const dialog = page.getByRole("dialog", { name: title });
    await expect(dialog.getByRole("heading", { name: title })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(openConfirmation).toBeFocused();
    await openConfirmation.press("Enter");
    const confirm = dialog.getByRole("button", {
      name: "Remove configuration content",
    });
    const checkbox = dialog.getByRole("checkbox", {
      name: "I confirm removal of the content for this exact revision.",
    });
    const priorWrites = removals.length;
    await confirm.click();
    await expect(checkbox).toBeFocused();
    expect(removals).toHaveLength(priorWrites);
    await checkbox.check();
    await confirm.click();
    if (kind === "mapping")
      await dialog.getByRole("button", { name: "Refresh and review" }).click();
    const receipt = page.getByRole("group", {
      name: kind + " revision v1 removal receipt",
    });
    await expect(receipt.getByRole("status")).toHaveText(
      "Configuration removal verified.",
    );
    await expect(receipt).toBeFocused();
    await expect(
      receipt.getByText(removals.at(-1)!.id, { exact: true }),
    ).toBeVisible();
    await expect(review).toHaveCount(0);
  }
  expect(removals.map(({ kind }) => kind)).toEqual(["mapping", "baseline"]);

  await page.reload();
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Devices", exact: true })
    .click();
  await page.getByRole("button", { name: "Review " + tag }).click();
  const mapping = page.getByRole("article").filter({
    hasText: "Configuration content removed",
  });
  await mapping.getByText("Review removal receipt", { exact: true }).click();
  await page
    .getByRole("button", { name: "Review baseline in this segment" })
    .click();
  await page.getByText("Approval history", { exact: true }).click();
  await page
    .getByRole("button", { name: /Version 1 · active · Content removed/ })
    .click();
  await expect(
    page.getByRole("button", { name: /Version 2 · active/ }),
  ).toBeVisible();
  await page
    .locator(".approval-history")
    .getByText("Review removal receipt", { exact: true })
    .click();
  for (const { kind, id } of removals) {
    await expect(
      page
        .getByRole("group", { name: kind + " revision v1 removal receipt" })
        .getByText(id, { exact: true }),
    ).toBeVisible();
  }
  expect(removals).toHaveLength(2);
  await expect(
    page.getByText("Original fictional mapping publication", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("Original fictional baseline publication", { exact: true }),
  ).toHaveCount(0);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);

  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});

test("admin registers, edits and archives an inventory record", async ({
  page,
}, testInfo) => {
  await signIn(page, "admin");
  const tag = "BROWSER-" + testInfo.project.name.toUpperCase();
  let postAttempts = 0;
  await page.route("**/api/v1/devices", async (route) => {
    if (route.request().method() === "POST") {
      postAttempts++;
      const response = await route.fetch();
      expect(response.status()).toBe(201);
      await route.abort("failed");
    } else await route.continue();
  });
  await page.getByRole("button", { name: "Register device" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Asset tag").fill(tag);
  await dialog.getByLabel("Device name").fill("Fictional browser device");
  await dialog.getByRole("button", { name: "Save inventory" }).click();
  await expect(
    dialog.getByText("The response was not confirmed."),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Save inventory" }),
  ).toBeDisabled();
  expect(postAttempts).toBe(1);
  await dialog.getByRole("button", { name: "Refresh and review" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: `Review ${tag}` }).click();
  await page
    .getByRole("button", { name: "Edit inventory", exact: true })
    .click();
  const currentSession = await (
    await page.request.get("/api/v1/auth/me")
  ).json();
  const device = await (
    await page.request.get("/api/v1/devices?limit=20")
  ).json();
  const record = device.items.find(
    (item: { asset_tag: string }) => item.asset_tag === tag,
  );
  const concurrentName = '<img src=x onerror="window.untrustedNameRan=true">';
  const competing = await page.request.patch(`/api/v1/devices/${record.id}`, {
    headers: {
      Origin: "http://127.0.0.1:3100",
      "X-CSRF-Token": currentSession.csrf_token,
    },
    data: {
      version: record.version,
      name: concurrentName,
      profile: record.profile,
      description: record.description,
    },
  });
  expect(competing.status()).toBe(200);
  await page
    .getByRole("dialog")
    .getByLabel("Device name")
    .fill("Stale browser edit");
  await page.getByRole("button", { name: "Save inventory" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
    "The change was not accepted.",
  );
  await expect(
    page.getByRole("button", { name: "Save inventory" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Refresh and review" }).click();
  await expect(
    page.getByRole("heading", { name: concurrentName, exact: true }),
  ).toBeVisible();
  await expect(page.locator("h1 img")).toHaveCount(0);
  expect(
    await page.evaluate(() => Object.hasOwn(window, "untrustedNameRan")),
  ).toBe(false);
  await page
    .getByRole("button", { name: "Edit inventory", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByLabel("Device name")
    .fill("Fictional renamed device");
  await page.getByRole("button", { name: "Save inventory" }).click();
  await expect(
    page.getByRole("heading", { name: "Fictional renamed device" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Archive record", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByLabel("Reason for archiving")
    .fill("Reviewed fictional browser archive");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Archive record", exact: true })
    .click();
  await expect(
    page.getByText("Archived inventory", { exact: true }),
  ).toBeVisible();
  const identitySummary = page.getByText(
    "Review device identity dependencies",
    { exact: true },
  );
  await identitySummary.focus();
  await page.keyboard.press("Enter");
  const identityReview = page.getByRole("region", {
    name: "Device identity dependency review",
  });
  await expect(
    identityReview.getByText("Archived inventory identity", { exact: true }),
  ).toBeVisible();
  await expect(identityReview.getByRole("listitem")).toHaveText([
    "Identity audit history",
  ]);
  await expect(identityReview.locator(".retention-heading svg")).toHaveCSS(
    "width",
    "36px",
  );
  const revoked = await page.request.post(
    `/api/v1/users/${currentSession.user.id}/revoke-sessions`,
    {
      headers: {
        Origin: "http://127.0.0.1:3100",
        "X-CSRF-Token": currentSession.csrf_token,
      },
    },
  );
  expect(revoked.status()).toBe(200);
  const signedOut = page.getByRole("heading", {
    name: "Sign in to your workspace",
  });
  try {
    await page
      .getByRole("button", { name: "Refresh record" })
      .click({ timeout: 5_000 });
  } catch (error) {
    // Session revalidation can remove the private UI before this click executes.
    if (!(await signedOut.isVisible())) throw error;
  }
  await expect(signedOut).toBeVisible();
  await expect(
    page.getByText("Fictional renamed device", { exact: true }),
  ).toHaveCount(0);
});
test("light workspace is accessible and does not overflow the viewport", async ({
  page,
}, testInfo) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await signIn(page, "analyst");
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
  expect(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth <=
        document.documentElement.clientWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: `artifacts/live-inventory-${testInfo.project.name}.png`,
    fullPage: true,
  });
});

test("keyboard dialog and cross-tab sign-out hide the old scope", async ({
  page,
  context,
}) => {
  await signIn(page, "admin");
  const opener = page.getByRole("button", { name: "Register device" });
  await opener.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Asset tag")).toBeFocused();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();
  const other = await context.newPage();
  await other.goto("/");
  await expect(
    other.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await other.getByRole("button", { name: "Sign out", exact: true }).click();
  for (const tab of [page, other]) {
    await tab.bringToFront();
    await expect(
      tab.getByRole("heading", { name: "Sign in to your workspace" }),
    ).toBeVisible();
    await expect(
      tab.getByText("Patient Monitor Demo", { exact: true }),
    ).toHaveCount(0);
    expect(
      await tab.evaluate(() => [localStorage.length, sessionStorage.length]),
    ).toEqual([0, 0]);
  }
  await other.close();
});

test("read failures hide stale records and require explicit retry", async ({
  page,
}) => {
  await signIn(page, "viewer");
  const url = "**/api/v1/devices?*";
  await page.route(url, (route) =>
    route.fulfill({
      status: 503,
      contentType: "text/plain",
      body: "untrusted raw upstream detail",
    }),
  );
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(
    page
      .getByRole("region", { name: "Registered devices", exact: true })
      .getByRole("alert"),
  ).toContainText("Information is unavailable");
  await expect(
    page.getByRole("button", { name: "Review DEV-PM-01" }),
  ).toHaveCount(0);
  await expect(page.getByText("untrusted raw upstream detail")).toHaveCount(0);
  await page.unroute(url);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(
    page.getByRole("button", { name: "Review DEV-PM-01" }),
  ).toBeVisible();
  await page.getByRole("searchbox").fill("absent-on-this-page");
  await expect(
    page.getByText("No records on this page match your filter."),
  ).toBeVisible();
  await page.getByRole("searchbox").fill("");
  // This explicit response mock exercises the empty UI state; other tests use real records.
  await page.route(url, (route) =>
    route.fulfill({ status: 200, json: { items: [], next_cursor: null } }),
  );
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(
    page.getByText("No registered devices in this view."),
  ).toBeVisible();
});

test("mapped policy scope stays visible outside the loaded segment chooser page", async ({
  page,
}) => {
  await signIn(page, "analyst");
  // Model a bounded chooser page that does not contain the mapping's actual segment.
  await page.route("**/api/v1/capture-segments?*", (route) =>
    route.fulfill({ status: 200, json: { items: [], next_cursor: null } }),
  );
  await page.getByRole("button", { name: "Review DEV-PM-01" }).click();
  await page
    .getByRole("button", { name: "Review baseline in this segment" })
    .click();
  const chooser = page.getByRole("combobox", {
    name: "Capture segment",
    exact: true,
  });
  const segment = await chooser.inputValue();
  expect(segment).toMatch(/^[a-f0-9-]{36}$/);
  await expect(chooser.locator("option:checked")).toHaveText(
    `Selected mapping segment · ${segment}`,
  );
  await expect(
    page.getByRole("heading", { name: "Approved peers · 2" }),
  ).toBeVisible();
});

test("retained device reads keep historical scope and clear labels from the selected inventory", async ({
  page,
}) => {
  await signIn(page, "admin");
  const result = await page.request.get("/api/v1/devices?limit=100");
  expect(result.status()).toBe(200);
  const items = (await result.json()).items as IntactDevice[];
  const original = items.find((item) => item.asset_tag === "DEV-PM-01");
  expect(original).toBeDefined();
  const device = original!;
  const retained = {
    id: device.id,
    tenant_id: device.tenant_id,
    version: device.version,
    created_at: device.created_at,
    updated_at: device.updated_at,
    archived_at: device.updated_at,
    state: "erased",
    erasure_id: crypto.randomUUID(),
  };
  await page.route(`**/api/v1/devices/${device.id}`, async (route) => {
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    await route.fulfill({ status: response.status(), json: retained });
  });
  await page.route("**/api/v1/devices?*", async (route) => {
    const response = await route.fetch();
    const query = new URL(route.request().url()).searchParams;
    if (query.get("limit") === "10") return route.fulfill({ response });
    const body = await response.json();
    expect(response.status()).toBe(200);
    await route.fulfill({
      status: response.status(),
      json: {
        ...body,
        items: body.items.flatMap((item: IntactDevice) =>
          item.id !== device.id
            ? [item]
            : query.get("include_archived") === "true"
              ? [retained]
              : [],
        ),
      },
    });
  });
  await page.getByLabel("Include archived").check();
  const trigger = page.getByRole("button", {
    name: `Review retained device ${device.id}`,
    exact: true,
  });
  await expect(trigger).toBeVisible();
  await expect(page.getByText(device.name, { exact: true })).toHaveCount(0);
  await trigger.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Retained device identity" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Cleared inventory content" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Static identity configuration" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Approved baseline" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Edit inventory" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Archive record" }),
  ).toHaveCount(0);
  await expect(page.getByText(device.name, { exact: true })).toHaveCount(0);

  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Baselines", exact: true })
    .click();
  const chooser = page.getByRole("combobox", {
    name: "Device for baseline review",
    exact: true,
  });
  for (let count = 0; count < 12; count++) {
    await expect(chooser).toBeVisible();
    if (await chooser.locator(`option[value="${device.id}"]`).count()) break;
    await page
      .getByRole("button", { name: "Next page of baseline inventory" })
      .click();
  }
  const selected = chooser.locator(`option[value="${device.id}"]`);
  await expect(selected).toContainText(device.asset_tag);
  await chooser.selectOption(device.id);
  await expect(selected).toHaveText(`Retained device · ${device.id}`);
  await expect(selected).not.toContainText(device.name);
  await expect(
    page.getByRole("combobox", { name: "Capture segment", exact: true }),
  ).toBeEnabled();

  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});
