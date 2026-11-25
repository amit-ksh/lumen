import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Route } from "@playwright/test";
import type { Inputs, Outputs } from "../../apps/web/src/lib/api/client.ts";
import {
  actorFor,
  captureJson,
  expect,
  openSignIn,
  test,
  type Page,
} from "./fixture";

type Preview = Outputs["audit_epoch_preview_api_v1_audit_epoch_preview_get"];
type Receipt =
  Outputs["audit_epoch_seal_receipt_api_v1_audit_epoch_seals__operation_id__get"];
type Seal = Inputs["approve_audit_epoch_api_v1_audit_epoch_seals_post"]["body"];
type AuditEvent =
  Outputs["audit_event_detail_api_v1_audit_events__event_id__get"];

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string; audit_epoch_scenarios?: boolean };
const previewPath = "/api/v1/audit/epoch-preview";
const sealPath = "/api/v1/audit/epoch-seals";
const auditPath = "/api/v1/audit-events";
const action = "retention.audit_epoch_sealed";
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const digest = /^[a-f0-9]{64}$/;

async function signIn(page: Page, role: "admin" | "viewer") {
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

async function openAudit(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Audit", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Audit history", exact: true }),
  ).toBeVisible();
}

function receiptRegion(page: Page) {
  return page.getByRole("region", {
    name: "Audit epoch seal receipt",
    exact: true,
  });
}

async function assertAccessible(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test("fresh epoch review discards a held preview after an unresolved seal", async ({
  page,
}, info) => {
  test.setTimeout(90_000);
  test.skip(
    !accounts.audit_epoch_scenarios || info.project.name !== "desktop",
    "Run this race in a fresh owned desktop --audit-epoch-scenarios lab.",
  );

  await signIn(page, "admin");
  await openAudit(page);
  const panel = page.getByRole("region", {
    name: "Audit epoch preview",
    exact: true,
  });
  await panel.locator("summary").click();
  await panel.getByLabel("Minimum entry age (days)", { exact: true }).fill("1");
  const run = panel.getByRole("button", {
    name: "Run read-only epoch preview",
    exact: true,
  });
  const review = page.getByRole("button", {
    name: "Review audit epoch seal",
    exact: true,
  });
  await run.click();
  await expect(review).toBeVisible();

  const sealRequest = (url: URL) => url.pathname === sealPath;
  const writes: Seal[] = [];
  const abortSeal = async (route: Route) => {
    if (route.request().method() !== "POST") return route.fallback();
    writes.push(route.request().postDataJSON() as Seal);
    await route.abort("failed");
  };
  const previewRequest = (url: URL) =>
    url.pathname === previewPath &&
    url.searchParams.get("retention_days") === "1";
  const held = Promise.withResolvers<{
    preview: Preview;
    request: ReturnType<Route["request"]>;
  }>();
  const release = Promise.withResolvers<void>();
  const finished = Promise.withResolvers<void>();
  void held.promise.catch(() => undefined);
  const holdPreview = async (route: Route) => {
    try {
      const response = await route.fetch({ maxRetries: 0, maxRedirects: 0 });
      expect(response.status()).toBe(200);
      held.resolve({
        preview: (await response.json()) as Preview,
        request: route.request(),
      });
      await release.promise;
      // The browser may already have cancelled delivery when scope was reset.
      await route.fulfill({ response }).catch(() => undefined);
    } catch (error) {
      held.reject(error);
      await route.abort().catch(() => undefined);
    } finally {
      finished.resolve();
    }
  };

  await page.route(sealRequest, abortSeal);
  try {
    await review.click();
    const dialog = page.getByRole("dialog", {
      name: "Seal audit epoch",
      exact: true,
    });
    const operation = dialog
      .getByText("Seal operation ID", { exact: true })
      .locator("xpath=following-sibling::dd");
    await expect(operation).toHaveText(uuid);
    const watchReceipt = sealPath + "/" + (await operation.innerText());
    await dialog
      .getByLabel("I confirm sealing this exact audit prefix.", { exact: true })
      .check();
    const [missing] = await Promise.all([
      page.waitForResponse(
        (response) =>
          response.request().method() === "GET" &&
          new URL(response.url()).pathname === watchReceipt,
      ),
      dialog.getByRole("button", { name: "Record audit epoch seal" }).click(),
    ]);
    expect(missing.status()).toBe(404);
    expect(writes).toHaveLength(1);

    const fresh = receiptRegion(page).getByRole("button", {
      name: "Review a fresh audit epoch plan",
      exact: true,
    });
    await expect(fresh).toBeVisible();
    await page.route(previewRequest, holdPreview, { times: 1 });
    await run.click();
    const pending = await held.promise;
    expect(pending.preview.seal_execution_available).toBe(true);
    expect(pending.preview.seal_plan_sha256).toMatch(digest);
    const cancelled = page.waitForEvent(
      "requestfailed",
      (request) => request === pending.request,
    );
    void cancelled.catch(() => undefined);

    const empty = await captureJson(
      page,
      "GET",
      (url) =>
        url.pathname === auditPath &&
        url.searchParams.get("action") === action &&
        url.searchParams.get("limit") === "2",
      () => fresh.click(),
    );
    expect(empty.status).toBe(200);
    expect(empty.body).toEqual({ items: [], next_cursor: null });
    const cleared = panel.getByText(
      "No epoch preview requested for this age.",
      { exact: true },
    );
    await expect(cleared).toBeVisible();
    release.resolve();
    await Promise.all([cancelled, finished.promise]);
    await expect(cleared).toBeVisible();
    await expect(review).toHaveCount(0);
    await expect(receiptRegion(page)).toHaveCount(0);
    expect(writes).toHaveLength(1);

    await run.click();
    await expect(review).toBeVisible();
    expect(writes).toHaveLength(1);
  } finally {
    release.resolve();
    await page.unroute(previewRequest, holdPreview);
    await page.unroute(sealRequest, abortSeal);
  }
});

test("an exact audit seal survives confirmation, receipt recovery and reload", async ({
  page,
}, info) => {
  test.setTimeout(90_000);
  test.skip(
    !accounts.audit_epoch_scenarios,
    "Run this test in a fresh owned --audit-epoch-scenarios lab per project.",
  );
  const loseResponse = info.project.name === "mobile";
  const writes: Seal[] = [];
  const auditEvents: AuditEvent[] = [];
  const sealRequest = (url: URL) => url.pathname === sealPath;
  const auditRead = (url: URL) =>
    url.pathname.startsWith(auditPath + "/") ||
    (url.pathname === auditPath && url.searchParams.get("action") === action);

  let observedOperation: string | undefined;
  let accept!: (receipt: Receipt) => void;
  let fail!: (error: unknown) => void;
  const committed = new Promise<Receipt>((resolve, reject) => {
    accept = resolve;
    fail = reject;
  });
  void committed.catch(() => undefined);
  const captureSeal = async (route: Route) => {
    if (route.request().method() !== "POST") return route.fallback();
    try {
      const intent = route.request().postDataJSON() as Seal;
      writes.push(intent);
      const response = await route.fetch({ maxRedirects: 0, maxRetries: 0 });
      expect(response.status()).toBe(200);
      const receipt = (await response.json()) as Receipt;
      if (loseResponse) await route.abort("failed");
      else await route.fulfill({ response });
      accept(receipt);
    } catch (error) {
      fail(error);
      await route.abort().catch(() => undefined);
    }
  };
  const captureAudit = async (route: Route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch({ maxRedirects: 0, maxRetries: 0 });
    if (response.ok()) {
      const body = (await response.json()) as
        AuditEvent | { items: AuditEvent[] };
      for (const event of "items" in body ? body.items : [body]) {
        if (event.action === action && event.resource_id === observedOperation)
          auditEvents.push(event);
      }
    }
    await route.fulfill({ response });
  };
  await page.route(sealRequest, captureSeal);
  await page.route(auditRead, captureAudit);

  try {
    await signIn(page, "admin");
    await openAudit(page);
    const panel = page.getByRole("region", {
      name: "Audit epoch preview",
      exact: true,
    });
    await panel.locator("summary").click();
    await panel
      .getByLabel("Minimum entry age (days)", { exact: true })
      .fill("1");
    const reviewed = await captureJson(
      page,
      "GET",
      (url) =>
        url.pathname === previewPath &&
        url.searchParams.get("retention_days") === "1",
      () =>
        panel
          .getByRole("button", {
            name: "Run read-only epoch preview",
            exact: true,
          })
          .click(),
    );
    expect(reviewed.status).toBe(200);
    const preview = reviewed.body as Preview;
    expect(preview).toMatchObject({
      retention_days: 1,
      seal_execution_available: true,
      seal_plan_sha256: expect.stringMatching(digest),
      verification: { status: "verified" },
      prefix: { dependency_sha256: expect.stringMatching(digest) },
    });
    if (!preview.prefix || !preview.seal_plan_sha256)
      throw new Error("Aged audit fixture requires a valid seal plan");

    const review = page.getByRole("button", {
      name: "Review audit epoch seal",
      exact: true,
    });
    const dialog = page.getByRole("dialog", {
      name: "Seal audit epoch",
      exact: true,
    });
    const consent = dialog.getByLabel(
      "I confirm sealing this exact audit prefix.",
      { exact: true },
    );
    const submit = dialog.getByRole("button", {
      name: "Record audit epoch seal",
      exact: true,
    });
    const operation = dialog
      .getByText("Seal operation ID", { exact: true })
      .locator("xpath=following-sibling::dd");

    await review.focus();
    await page.keyboard.press("Enter");
    await expect(dialog).toBeVisible();
    await expect(operation).toHaveText(uuid);
    const cancelled = await operation.innerText();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(review).toBeFocused();
    expect(writes).toHaveLength(0);

    await review.click();
    await expect(operation).toHaveText(uuid);
    const id = await operation.innerText();
    expect(id).not.toBe(cancelled);
    observedOperation = id;
    await expect(
      dialog.getByText(preview.seal_plan_sha256, { exact: true }),
    ).toBeVisible();
    await expect(consent).not.toBeChecked();
    await submit.click();
    await expect(dialog).toBeVisible();
    expect(writes).toHaveLength(0);
    await assertAccessible(page);

    const receiptPath = (url: URL) => url.pathname === sealPath + "/" + id;
    const region = receiptRegion(page);
    const recorded = region.getByText("Audit epoch seal recorded.", {
      exact: true,
    });
    await consent.check();
    let receipt: Receipt;
    let independent: Awaited<ReturnType<typeof captureJson>>;
    if (loseResponse) {
      await page.route(
        receiptPath,
        (route) =>
          route.fulfill({
            status: 404,
            json: {
              error: { code: "not_found", message: "Resource not found" },
              request_id: crypto.randomUUID(),
            },
          }),
        { times: 1 },
      );
      const [upstream, unavailable] = await Promise.all([
        committed,
        page.waitForResponse(
          (response) =>
            response.request().method() === "GET" &&
            receiptPath(new URL(response.url())),
        ),
        submit.click(),
      ]);
      expect(unavailable.status()).toBe(404);
      receipt = upstream;
      const check = page.getByRole("button", {
        name: "Check seal receipt",
        exact: true,
      });
      await expect(check).toBeVisible();
      await expect(recorded).toHaveCount(0);
      expect(writes).toHaveLength(1);
      independent = await captureJson(page, "GET", receiptPath, () =>
        check.click(),
      );
    } else {
      [receipt, independent] = await Promise.all([
        committed,
        captureJson(page, "GET", receiptPath, () => submit.click()),
      ]);
    }
    expect(independent.status).toBe(200);
    expect(independent.body).toEqual(receipt);
    expect(receipt).toMatchObject({
      id,
      tenant_id: preview.verification.tenant_id,
      retention_days: preview.retention_days,
      max_entries: preview.verification.max_entries,
      plan_sha256: preview.seal_plan_sha256,
      head_sequence: preview.verification.head_sequence,
      head_hash: preview.verification.head_hash,
      through_sequence: preview.prefix.through_sequence,
      through_hash: preview.prefix.through_hash,
      dependency_sha256: preview.prefix.dependency_sha256,
    });
    expect(writes).toEqual([
      {
        operation_id: id,
        retention_days: 1,
        max_entries: preview.verification.max_entries,
        plan_sha256: preview.seal_plan_sha256,
        confirm_seal: true,
      },
    ]);
    await expect(dialog).toHaveCount(0);
    await expect(recorded).toBeVisible();
    await expect(region.getByText(id, { exact: true })).toBeVisible();
    await expect(
      region.getByText(receipt.plan_sha256, { exact: true }),
    ).toBeVisible();
    expect(auditEvents).toContainEqual(
      expect.objectContaining({
        id: receipt.audit_id,
        tenant_id: receipt.tenant_id,
        actor_id: receipt.actor_id,
        actor_type: "user",
        resource_id: receipt.id,
        action,
        resource_type: "audit_epoch_seal",
        sequence: String(BigInt(receipt.head_sequence) + BigInt(1)),
        previous_hash: receipt.head_hash,
        metadata: expect.objectContaining({
          audit_epoch_seal_sha256: expect.stringMatching(digest),
        }),
      }),
    );
    await assertAccessible(page);

    const knownAuditReads = auditEvents.length;
    const restored = await captureJson(page, "GET", receiptPath, async () => {
      await page.reload();
      await openAudit(page);
    });
    expect(restored.status).toBe(200);
    expect(restored.body).toEqual(receipt);
    await expect(recorded).toBeVisible();
    expect(auditEvents.length).toBeGreaterThan(knownAuditReads);
    expect(writes).toHaveLength(1);

    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Sign in to your workspace" }),
    ).toBeVisible();
    await signIn(page, "viewer");
    await expect(
      page
        .getByRole("navigation", { name: "Main navigation", exact: true })
        .getByRole("button", { name: "Audit", exact: true }),
    ).toHaveCount(0);
    await expect(region).toHaveCount(0);
    expect((await page.request.get(sealPath + "/" + id)).status()).toBe(403);
    expect(writes).toHaveLength(1);
  } finally {
    await page.unroute(sealRequest, captureSeal);
    await page.unroute(auditRead, captureAudit);
  }
});
