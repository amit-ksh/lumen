import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Route } from "@playwright/test";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";
import {
  actorFor,
  captureJson,
  expect,
  openSignIn,
  test,
  type Page,
} from "./fixture";

type DeviceRead = Outputs["device_detail_api_v1_devices__device_id__get"];
type Approval =
  Outputs["identity_retention_receipt_api_v1_retention_identity_approvals__operation_id__get"];
type Plan =
  Outputs["identity_retention_erasure_plan_api_v1_retention_identity_approvals__operation_id__erasure_get"];
type Receipt =
  Outputs["retained_device_erasure_receipt_api_v1_retention_device_erasures__operation_id__get"];

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  identity_approval_cases?: Record<string, { device: string; tag: string }>;
};
const approvalBase = "/api/v1/retention-identity-approvals/";
const receiptBase = "/api/v1/retention-device-erasures/";
const digest = /^[a-f0-9]{64}$/;
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const dialogTitle = "Remove archived device content";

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

async function openDevice(page: Page, button: string | RegExp) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Devices", exact: true })
    .click();
  await page.getByLabel("Include archived", { exact: true }).check();
  await page.getByRole("button", { name: button, exact: true }).click();
}

function removalReceipt(page: Page) {
  return page.getByRole("region", {
    name: "Device removal receipt",
    exact: true,
  });
}

async function accessible(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}

async function readDevice(page: Page, id: string) {
  const response = await page.request.get("/api/v1/devices/" + id);
  expect(response.status()).toBe(200);
  return (await response.json()) as DeviceRead;
}

async function approveRemovalScope(page: Page, id: string) {
  await page
    .getByText("Review device identity dependencies", { exact: true })
    .click();
  const review = page.getByRole("region", {
    name: "Device identity dependency review",
    exact: true,
  });
  const fingerprint = review.getByText(digest);
  await expect(fingerprint).toBeVisible();
  const exactReview = await fingerprint.innerText();
  await review
    .getByRole("button", {
      name: "Review identity retention approval",
      exact: true,
    })
    .click();
  const confirmation = page.getByRole("dialog", {
    name: "Approve identity retention",
  });
  await expect(
    confirmation.getByText(exactReview, { exact: true }),
  ).toBeVisible();
  await confirmation
    .getByLabel("I approve the exact identity scope and timing.")
    .check();
  const approved = await captureJson(
    page,
    "POST",
    (url) =>
      url.pathname ===
      "/api/v1/retention-identities/device/" + id + "/approval",
    () =>
      confirmation
        .getByRole("button", {
          name: "Record identity retention approval",
          exact: true,
        })
        .click(),
  );
  expect(approved.status).toBe(200);
  const approval = approved.body as Approval;
  expect(approval).toMatchObject({
    id: expect.stringMatching(uuid),
    identity_id: id,
    kind: "device",
    review_sha256: exactReview,
  });
  await expect(
    page
      .getByRole("group", {
        name: "Identity retention approval receipt",
        exact: true,
      })
      .getByText(approval.id, { exact: true }),
  ).toBeVisible();
  return approval;
}

test("approved device removal keeps the retained identity and exact receipt", async ({
  page,
}, info) => {
  test.setTimeout(90_000);
  const fixture = accounts.identity_approval_cases?.[info.project.name];
  if (!fixture) {
    test.skip(
      true,
      "Run device-erasure.spec.ts in a fresh owned --identity-approval-scenarios lab.",
    );
    return;
  }
  await signIn(page, "admin");
  await openDevice(page, "Review " + fixture.tag);
  const original = await readDevice(page, fixture.device);
  if ("state" in original)
    throw new Error("Fresh aged device fixture required");
  expect(original.archived_at).not.toBeNull();
  expect(original.archive_reason).not.toBeNull();
  await expect(
    page.getByRole("heading", { name: original.name, exact: true }),
  ).toBeVisible();

  const approval = await approveRemovalScope(page, fixture.device);
  const path = approvalBase + approval.id + "/erasure";
  const planned = await captureJson(
    page,
    "GET",
    (url) => url.pathname === path,
    () =>
      page
        .getByText("Review identity removal preview", { exact: true })
        .click(),
  );
  expect(planned.status).toBe(200);
  const plan = planned.body as Plan;
  expect(plan).toMatchObject({
    approval_id: approval.id,
    identity_id: original.id,
    plan_sha256: expect.stringMatching(digest),
    execution_available: true,
    clear_fields: [
      "asset_tag",
      "name",
      "profile",
      "description",
      "archive_reason",
    ],
  });

  const trigger = page.getByRole("button", {
    name: "Review device removal",
    exact: true,
  });
  const dialog = page.getByRole("dialog", { name: dialogTitle, exact: true });
  const heading = dialog.getByRole("heading", {
    name: dialogTitle,
    exact: true,
  });
  const consent = dialog.getByLabel(
    "I confirm removal of the five reviewed device fields.",
  );
  const submit = dialog.getByRole("button", {
    name: "Remove device content",
    exact: true,
  });
  const operationReference = dialog
    .getByText("Removal operation ID", { exact: true })
    .locator("xpath=following-sibling::dd");
  const writes: unknown[] = [];
  const loseResponse = info.project.name === "mobile";
  let accept!: (value: Receipt) => void;
  let fail!: (error: unknown) => void;
  const committed = new Promise<Receipt>((resolve, reject) => {
    accept = resolve;
    fail = reject;
  });
  // There can be no response to await before a confirmed submit.
  void committed.catch(() => undefined);
  const matches = (url: URL) => url.pathname === path;
  async function captureWrite(route: Route) {
    if (route.request().method() !== "POST") return route.fallback();
    try {
      writes.push(route.request().postDataJSON());
      const response = await route.fetch({ maxRetries: 0, maxRedirects: 0 });
      expect(response.status()).toBe(200);
      const receipt = (await response.json()) as Receipt;
      if (loseResponse) await route.abort("failed");
      else await route.fulfill({ response });
      accept(receipt);
    } catch (error) {
      fail(error);
      await route.abort().catch(() => undefined);
    }
  }
  await page.route(matches, captureWrite);

  try {
    await trigger.focus();
    await page.keyboard.press("Enter");
    await expect(heading).toBeFocused();
    await expect(operationReference).toHaveText(uuid);
    const cancelledOperation = await operationReference.innerText();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(trigger).toBeFocused();
    expect(writes).toHaveLength(0);
    expect(
      (await page.request.get(receiptBase + cancelledOperation)).status(),
    ).toBe(404);

    await trigger.click();
    await expect(operationReference).toHaveText(uuid);
    const operation = await operationReference.innerText();
    expect(operation).not.toBe(cancelledOperation);
    await expect(
      dialog.getByText(plan.plan_sha256, { exact: true }),
    ).toBeVisible();
    await expect(consent).not.toBeChecked();
    await submit.click();
    await expect(dialog).toBeVisible();
    expect((await page.request.get(receiptBase + operation)).status()).toBe(
      404,
    );
    expect(writes).toHaveLength(0);
    expect(await readDevice(page, fixture.device)).toEqual(original);
    await accessible(page);

    await consent.check();
    const receiptPath = (url: URL) => url.pathname === receiptBase + operation;
    let receipt: Receipt;
    let verified: Awaited<ReturnType<typeof captureJson>>;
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
      const [upstream, firstReadback] = await Promise.all([
        committed,
        page.waitForResponse(
          (response) =>
            response.request().method() === "GET" &&
            receiptPath(new URL(response.url())),
        ),
        submit.click(),
      ]);
      receipt = upstream;
      expect(firstReadback.status()).toBe(404);
      const reviewCurrent = removalReceipt(page).getByRole("button", {
        name: "Review current removal plan",
        exact: true,
      });
      await expect(reviewCurrent).toBeVisible();
      let retained: Awaited<ReturnType<typeof captureJson>> | undefined;
      verified = await captureJson(page, "GET", receiptPath, async () => {
        retained = await captureJson(
          page,
          "GET",
          (url) => url.pathname === "/api/v1/devices/" + fixture.device,
          () => reviewCurrent.click(),
        );
      });
      expect(retained?.status).toBe(200);
      expect(retained?.body).toMatchObject({
        id: fixture.device,
        state: "erased",
        erasure_id: operation,
      });
    } else {
      [receipt, verified] = await Promise.all([
        committed,
        captureJson(page, "GET", receiptPath, () => submit.click()),
      ]);
    }
    expect(verified.status).toBe(200);
    expect(verified.body).toEqual(receipt);
    expect(writes).toEqual([
      {
        operation_id: operation,
        confirm_erasure: true,
        plan_sha256: plan.plan_sha256,
      },
    ]);
    expect(receipt).toMatchObject({
      id: operation,
      tenant_id: original.tenant_id,
      approval_id: approval.id,
      device_id: original.id,
      device_version: original.version,
      archived_at: original.archived_at,
      plan_sha256: plan.plan_sha256,
    });
    await expect(dialog).toHaveCount(0);
    const retainedHeading = page.getByRole("heading", {
      name: "Retained device identity",
      exact: true,
    });
    await expect(retainedHeading).toBeVisible();
    const region = removalReceipt(page);
    await expect(
      region.getByText("Device content removal recorded.", { exact: true }),
    ).toBeVisible();
    await expect(region.getByText(operation, { exact: true })).toBeVisible();
    await expect(
      region.getByText(plan.plan_sha256, { exact: true }),
    ).toBeVisible();
    await expect(page.getByText(original.name, { exact: true })).toHaveCount(0);
    await expect(
      page.getByText(original.asset_tag, { exact: true }),
    ).toHaveCount(0);
    if (original.archive_reason) {
      await expect(page.getByText(original.archive_reason)).toHaveCount(0);
    }
    const preserved = {
      id: original.id,
      tenant_id: original.tenant_id,
      version: original.version,
      created_at: original.created_at,
      updated_at: original.updated_at,
      archived_at: original.archived_at,
      state: "erased",
    };
    expect(await readDevice(page, fixture.device)).toEqual({
      ...preserved,
      erasure_id: operation,
    });
    await accessible(page);

    const retainedRow = new RegExp(
      "^Review retained device " + fixture.device + "$",
      "i",
    );
    await page
      .getByRole("button", { name: "Back to devices", exact: true })
      .click();
    await expect(page.getByRole("button", { name: retainedRow })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Review " + fixture.tag, exact: true }),
    ).toHaveCount(0);
    await page.reload();
    const recovered = await captureJson(
      page,
      "GET",
      (url) => url.pathname === receiptBase + operation,
      () => openDevice(page, retainedRow),
    );
    expect(recovered.status).toBe(200);
    expect(recovered.body).toEqual(receipt);
    await expect(retainedHeading).toBeVisible();
    await expect(region.getByText(operation, { exact: true })).toBeVisible();
    await expect(
      region.getByText(plan.plan_sha256, { exact: true }),
    ).toBeVisible();
    expect(writes).toHaveLength(1);

    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Sign in to your workspace" }),
    ).toBeVisible();
    await signIn(page, "viewer");
    await openDevice(page, retainedRow);
    await expect(retainedHeading).toBeVisible();
    expect(await readDevice(page, fixture.device)).toEqual({
      ...preserved,
      erasure_id: null,
    });
    await expect(region).toHaveCount(0);
    await expect(page.getByText(operation, { exact: true })).toHaveCount(0);
    await expect(page.getByText(plan.plan_sha256, { exact: true })).toHaveCount(
      0,
    );
    expect((await page.request.get(receiptBase + operation)).status()).toBe(
      403,
    );
    expect(writes).toHaveLength(1);
  } finally {
    await page.unroute(matches, captureWrite);
  }
});
