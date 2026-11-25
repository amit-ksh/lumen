import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Request } from "@playwright/test";
import {
  actorFor,
  captureJson,
  expect,
  openSignIn,
  test,
  type Page,
} from "./fixture";

type Scenario = { device: string; tag: string; source: string; run: string };
type ApprovalReceipt = {
  id: string;
  kind: "device" | "source";
  identity_id: string;
  policy_version: number;
  review_sha256: string;
};

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  identity_approval_cases?: Record<string, Scenario>;
};
const receiptBase = "/api/v1/retention-identity-approvals/";
const approvalLabel = "Review identity retention approval";
const fingerprint = /^[a-f0-9]{64}$/;
const operation = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;

async function signIn(page: Page, role: "admin" | "viewer" = "admin") {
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

async function navigate(page: Page, name: "Devices" | "Settings") {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
}

async function sourceReview(page: Page, caseData: Scenario) {
  await navigate(page, "Settings");
  const sources = page.getByRole("region", { name: "Synthetic source review" });
  await sources
    .getByRole("button", {
      name: "View retention run for metadata-v1-normal " + caseData.source,
      exact: true,
    })
    .click();
  await expect(
    sources.getByText(caseData.run, { exact: true }).first(),
  ).toBeVisible();
  await sources
    .getByText("Review source identity dependencies", { exact: true })
    .click();
  const review = sources.getByRole("region", {
    name: "Source identity dependency review",
    exact: true,
  });
  await expect(
    review.getByText("Replay closed by retention", { exact: true }),
  ).toBeVisible();
  return review;
}

function approvalDialog(page: Page) {
  return page.getByRole("dialog", { name: "Approve identity retention" });
}

function receiptRegion(page: Page) {
  return page.getByRole("group", {
    name: "Identity retention approval receipt",
    exact: true,
  });
}

async function accessible(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}

const deviceClearFields = [
  "asset_tag",
  "name",
  "profile",
  "description",
  "archive_reason",
];
const devicePreservedFields = [
  "id",
  "tenant_id",
  "version",
  "created_at",
  "updated_at",
  "archived_at",
];
const sourcePreservedFields = [
  "id",
  "tenant_id",
  "sensor_id",
  "capture_segment_id",
  "created_credential_id",
  "fixture_id",
  "simulation_run_id",
  "source_type",
  "provenance",
  "manifest_sha256",
  "content_sha256",
  "record_count",
  "synthetic_start_at",
  "synthetic_end_at",
  "created_at",
];

async function verifyRemovalPreview(
  page: Page,
  approval: ApprovalReceipt,
  expectedCopy: string,
) {
  const path = receiptBase + approval.id + "/erasure";
  const device = approval.kind === "device";
  const mutations: string[] = [];
  function trackMutation(request: Request) {
    if (
      new URL(request.url()).pathname.startsWith("/api/v1/retention-") &&
      !["GET", "HEAD"].includes(request.method())
    )
      mutations.push(request.method());
  }
  page.on("request", trackMutation);
  try {
    const trigger = receiptRegion(page).getByText(
      "Review identity removal preview",
      { exact: true },
    );
    await trigger.focus();
    const read = await captureJson(
      page,
      "GET",
      (url) => url.pathname === path,
      () => page.keyboard.press("Enter"),
    );
    expect(read.status).toBe(200);
    const plan = read.body as { plan_sha256: string };
    expect(plan).toMatchObject({
      approval_id: approval.id,
      kind: approval.kind,
      identity_id: approval.identity_id,
      policy_version: approval.policy_version,
      review_sha256: approval.review_sha256,
      plan_sha256: expect.stringMatching(fingerprint),
      clear_fields: device ? deviceClearFields : [],
      preserved_fields: device ? devicePreservedFields : sourcePreservedFields,
      execution_available: device,
    });
    const preview = receiptRegion(page).getByRole("region", {
      name: "Identity removal preview",
      exact: true,
    });
    await expect(
      preview.getByText("Plan fingerprint", { exact: true }),
    ).toBeVisible();
    await expect(
      preview.getByText(plan.plan_sha256, { exact: true }),
    ).toBeVisible();
    await expect(
      preview.getByText(expectedCopy, { exact: true }),
    ).toBeVisible();
    for (const label of [
      "Asset tag",
      "Name",
      "Profile",
      "Description",
      "Archive rationale",
    ]) {
      const row = preview.getByText(label, { exact: true });
      if (device) await expect(row).toBeVisible();
      else await expect(row).toHaveCount(0);
    }
    await accessible(page);
    expect(mutations).toEqual([]);
  } finally {
    page.off("request", trackMutation);
  }
}

test("approved archived identity keeps its verified device receipt", async ({
  page,
}, info) => {
  test.setTimeout(75_000);
  const caseData = accounts.identity_approval_cases?.[info.project.name];
  if (!caseData) {
    test.skip(true, "Use the owned --identity-approval-scenarios lab.");
    return;
  }
  await signIn(page);
  await navigate(page, "Devices");
  await page
    .getByRole("button", { name: "Review DEV-PM-01", exact: true })
    .click();
  await page
    .getByText("Review device identity dependencies", { exact: true })
    .click();
  const review = page.getByRole("region", {
    name: "Device identity dependency review",
    exact: true,
  });
  await expect(
    review.getByText("Active inventory identity", { exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: approvalLabel })).toHaveCount(
    0,
  );
  await page
    .getByRole("button", { name: "Back to devices", exact: true })
    .click();
  await page.getByLabel("Include archived").check();
  await page
    .getByRole("button", { name: "Review " + caseData.tag, exact: true })
    .click();
  await page
    .getByText("Review device identity dependencies", { exact: true })
    .click();
  await expect(
    review.getByText("Identity retention period has elapsed", { exact: true }),
  ).toBeVisible();
  const binding = review.getByText(fingerprint);
  await expect(binding).toBeVisible();
  const digest = await binding.innerText();
  const trigger = review.getByRole("button", {
    name: approvalLabel,
    exact: true,
  });
  await trigger.focus();
  await page.keyboard.press("Enter");
  const dialog = approvalDialog(page);
  await expect(
    dialog.getByRole("heading", {
      name: "Approve identity retention",
      exact: true,
    }),
  ).toBeFocused();
  await expect(dialog.getByText(digest, { exact: true })).toBeVisible();
  await expect(
    dialog.getByText("Approval operation ID", { exact: true }),
  ).toBeVisible();
  const approvalReference = dialog
    .getByText("Approval operation ID", { exact: true })
    .locator("xpath=following-sibling::dd");
  await expect(approvalReference).toHaveText(operation);
  const operationId = await approvalReference.innerText();
  expect(operationId).toMatch(operation);
  const confirm = dialog.getByLabel(
    "I approve the exact identity scope and timing.",
  );
  const submit = dialog.getByRole("button", {
    name: "Record identity retention approval",
  });
  await expect(confirm).not.toBeChecked();
  await submit.click();
  const missing = await page.request.get(receiptBase + operationId);
  expect(missing.status()).toBe(404);
  await expect(dialog).toBeVisible();
  await accessible(page);
  await confirm.check();
  const path =
    "/api/v1/retention-identities/device/" + caseData.device + "/approval";
  const recorded = await captureJson(
    page,
    "POST",
    (url) => url.pathname === path,
    () => submit.click(),
  );
  expect(recorded.status).toBe(200);
  expect(recorded.body).toMatchObject({
    id: operationId,
    kind: "device",
    identity_id: caseData.device,
    review_sha256: digest,
  });
  const receipt = receiptRegion(page);
  await expect(
    receipt.getByText("Identity retention approval recorded.", { exact: true }),
  ).toBeVisible();
  await expect(receipt.getByText(operationId, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: approvalLabel })).toHaveCount(
    0,
  );
  await verifyRemovalPreview(
    page,
    recorded.body as ApprovalReceipt,
    "Device identifiers, archive clocks and historical references are preserved.",
  );
  const stored = await page.request.get(receiptBase + operationId);
  expect(stored.status()).toBe(200);
  expect(await stored.json()).toEqual(recorded.body);
});

test("source approval rediscovers its exact receipt after a lost response and reload", async ({
  page,
}, info) => {
  test.setTimeout(90_000);
  const caseData = accounts.identity_approval_cases?.[info.project.name];
  if (!caseData) {
    test.skip(true, "Use the owned --identity-approval-scenarios lab.");
    return;
  }
  await signIn(page);
  const review = await sourceReview(page, caseData);
  await expect(
    review.getByText("Source completion receipt", { exact: true }),
  ).toBeVisible();
  const digest = await review.getByText(fingerprint).innerText();
  await page.getByRole("button", { name: approvalLabel, exact: true }).click();
  const dialog = approvalDialog(page);
  let posts = 0;
  let accepted: ApprovalReceipt | undefined;
  const path =
    "/api/v1/retention-identities/source/" + caseData.source + "/approval";
  const isApproval = (url: URL) => url.pathname === path;
  await page.route(isApproval, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    posts += 1;
    const response = await route.fetch({ maxRetries: 0, maxRedirects: 0 });
    expect(response.status()).toBe(200);
    accepted = (await response.json()) as ApprovalReceipt;
    expect(route.request().postDataJSON()).toEqual({
      operation_id: accepted.id,
      confirm_approval: true,
      policy_version: accepted.policy_version,
      review_sha256: digest,
    });
    expect(accepted).toMatchObject({
      kind: "source",
      identity_id: caseData.source,
      review_sha256: digest,
    });
    await route.abort("failed");
  });
  await dialog
    .getByLabel("I approve the exact identity scope and timing.")
    .check();
  await dialog
    .getByRole("button", { name: "Record identity retention approval" })
    .click();
  await expect(
    dialog.getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  const stored = accepted!;
  expect(stored.id).toMatch(operation);
  await dialog
    .getByRole("button", { name: "Close and review records", exact: true })
    .click();
  await expect(
    receiptRegion(page).getByText(stored.id, { exact: true }),
  ).toBeVisible();
  await page.reload();
  const response = await captureJson(
    page,
    "GET",
    (url) => url.pathname === receiptBase + stored.id,
    () => sourceReview(page, caseData),
  );
  expect(response.status).toBe(200);
  expect(response.body).toEqual(stored);
  const receipt = receiptRegion(page);
  await expect(
    receipt.getByText("Identity retention approval recorded.", { exact: true }),
  ).toBeVisible();
  await expect(receipt.getByText(stored.id, { exact: true })).toBeVisible();
  await verifyRemovalPreview(
    page,
    stored,
    "Source replay identity is preserved. No additional source fields are listed for removal.",
  );
  expect(posts).toBe(1);
});

test("viewer cannot inspect archived-device retention approval", async ({
  page,
}, info) => {
  const caseData = accounts.identity_approval_cases?.[info.project.name];
  if (!caseData) {
    test.skip(true, "Use the owned --identity-approval-scenarios lab.");
    return;
  }
  await signIn(page, "viewer");
  await navigate(page, "Devices");
  await page.getByLabel("Include archived").check();
  await page
    .getByRole("button", { name: "Review " + caseData.tag, exact: true })
    .click();
  await expect(
    page.getByText("Archived inventory", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Review device identity dependencies", { exact: true }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: approvalLabel })).toHaveCount(
    0,
  );
  const denied = await page.request.get(
    "/api/v1/retention-identities/device/" + caseData.device,
  );
  expect(denied.status()).toBe(403);
});
