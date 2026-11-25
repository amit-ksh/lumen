import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import {
  actorFor,
  openSignIn,
  settleAnimations,
  test,
  expect,
  type Page,
} from "./fixture";

type Scenario = { eligible: string; failed: string; run: string };
const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  retention_cases: Record<string, Scenario>;
  positive_expiry_scenarios?: boolean;
  positive_expiry_project?: string;
};

const policyPath = "/api/v1/retention-policy";
const runPath = "/api/v1/retention-runs";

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
async function settings(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Settings", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Settings", exact: true }),
  ).toBeVisible();
}
async function accessible(page: Page) {
  await settleAnimations(page);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}

test("retention settings and browser API require administrator authority", async ({
  page,
}) => {
  await signIn(page, "viewer");
  await expect(
    page.getByRole("button", { name: "Settings", exact: true }),
  ).toHaveCount(0);
  expect((await page.request.get(policyPath)).status()).toBe(403);
  expect(
    (await page.request.get("/api/v1/retention-candidates")).status(),
  ).toBe(403);
  expect((await page.request.get("/api/v1/retention-sessions")).status()).toBe(
    403,
  );
  expect(
    (await page.request.get("/api/v1/retention-credentials")).status(),
  ).toBe(403);
  expect(
    (await page.request.get("/api/v1/retention-heartbeats")).status(),
  ).toBe(403);
});

test("retention policy review binds approval and handles a competing change", async ({
  page,
  authority,
}) => {
  await signIn(page);
  await settings(page);
  const edit = page.getByRole("button", {
    name: "Edit retention policy",
    exact: true,
  });
  const dialog = page.getByRole("dialog", {
    name: "Edit retention policy",
    exact: true,
  });

  async function draft(days: number) {
    await edit.click();
    await dialog.getByLabel("Enable completed-source retention").check();
    await dialog.getByLabel("Retention period in days").fill(String(days));
    await dialog
      .getByLabel("Approval rationale")
      .fill("Fictional reviewed retention period");
    await dialog
      .getByRole("button", { name: "Review policy change", exact: true })
      .click();
    await expect(
      dialog.getByRole("heading", { name: "Review policy change" }),
    ).toBeFocused();
  }
  async function approve() {
    await dialog.getByLabel("I approve this retention policy.").check();
    await dialog
      .getByRole("button", { name: "Approve retention policy", exact: true })
      .click();
  }
  const before = await (await page.request.get(policyPath)).json();
  const proposed = before.completed_source_days === 1 ? 2 : 1;
  await draft(proposed);
  await accessible(page);
  const competing = await authority.client.patch(policyPath, {
    headers: {
      Origin: "http://127.0.0.1:3100",
      "X-CSRF-Token": authority.csrf,
    },
    data: {
      version: before.version,
      completed_source_days: proposed,
      rationale: "Fictional competing approval",
    },
  });
  expect(competing.status()).toBe(200);
  await approve();
  await expect(dialog.getByText("The change was not accepted.")).toBeVisible();
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await draft(proposed === 1 ? 2 : 1);
  await approve();
  await expect(
    page.getByText(
      "Retention policy confirmed at version " + (before.version + 2) + ".",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    page.getByText("Completed-source retention enabled", { exact: true }),
  ).toBeVisible();
});

test("administrator reviews retained positive evidence dependencies", async ({
  page,
}) => {
  test.skip(
    Boolean(accounts.positive_expiry_scenarios),
    "The --positive-expiry-scenarios lab seeds a one-day positive period; this test needs the default disabled period.",
  );
  let duplicateKeys = 0;
  page.on("console", (message) => {
    if (message.text().includes("Encountered two children with the same key"))
      duplicateKeys++;
  });
  await signIn(page);
  const skip = page.getByRole("link", { name: "Skip to main content" });
  await skip.focus();
  await expect(skip).toBeFocused();
  await skip.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  await settings(page);
  const sources = page.getByRole("region", { name: "Synthetic source review" });
  const requests: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/positive-evidence"))
      requests.push(request.url());
  });
  await sources
    .getByRole("button", { name: /Review source metadata-v1-failures/ })
    .click();
  await expect(
    sources.getByRole("heading", { name: "Source eligibility" }),
  ).toBeFocused();
  const identitySummary = sources.getByText(
    "Review source identity dependencies",
    { exact: true },
  );
  let identityResponses = 0;
  await page.route(
    "**/api/v1/retention-identities/source/*",
    async (route) => {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const data = await response.json();
      await route.fulfill({
        response,
        json:
          ++identityResponses === 1
            ? { ...data, identity_id: "40000000-0000-4000-8000-000000000000" }
            : {
                ...data,
                binding: { status: "bound", review_sha256: "f".repeat(64) },
              },
      });
    },
    { times: 2 },
  );
  await identitySummary.focus();
  await page.keyboard.press("Enter");
  const identityError = sources
    .getByRole("alert")
    .filter({ hasText: "Information is unavailable" });
  await expect(identityError).toBeVisible();
  await identityError.getByRole("button", { name: "Try again" }).click();
  await expect(identityError).toBeVisible();
  await identityError.getByRole("button", { name: "Try again" }).click();
  const identity = sources.getByRole("region", {
    name: "Source identity dependency review",
  });
  await expect(
    identity.getByText("Source completion recorded", { exact: true }),
  ).toBeVisible();
  await expect(
    identity.getByText("Retained event evidence", { exact: true }),
  ).toBeVisible();
  await expect(
    identity.getByText("Source completion receipt", { exact: true }),
  ).toBeVisible();
  const summary = sources.getByText("Positive evidence dependencies", {
    exact: true,
  });
  await expect(summary).toBeVisible();
  expect(requests).toHaveLength(0);
  await summary.focus();
  await page.keyboard.press("Enter");
  await expect(
    sources.getByText(
      "Positive evidence remains protected by source retention.",
    ),
  ).toBeVisible();
  const detail = sources.locator("details").filter({
    has: page.getByText("Positive evidence dependencies", { exact: true }),
  });
  await expect(
    detail.locator("dt").getByText("Connected sources", { exact: true }),
  ).toBeVisible();
  await expect(
    detail.getByText("Positive evidence retention is disabled", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    detail.getByText("Retention period ends", { exact: true }),
  ).toHaveCount(0);
  await expect(
    detail
      .locator("dt")
      .getByText("Held manual investigations", { exact: true }),
  ).toBeVisible();
  expect(requests).toHaveLength(1);
  await accessible(page);
  // Any other completed source collapses the open detail; peer-edges exists in every lab seed.
  await sources
    .getByRole("button", { name: /Review source metadata-v1-peer-edges/ })
    .first()
    .click();
  await expect(summary).toBeVisible();
  await expect(detail).toHaveJSProperty("open", false);
  await expect(identity).toHaveCount(0);
  expect(requests).toHaveLength(1);
  expect(duplicateKeys).toBe(0);
});

test("administrator recovers the exact positive evidence expiry receipt", async ({
  page,
}, info) => {
  test.skip(
    !accounts.positive_expiry_scenarios,
    "Use the owned --positive-expiry-scenarios lab for one browser project.",
  );
  // The lab seeds one set of retired cases and this test consumes them, so only the first selected project can run it.
  test.skip(
    info.project.name !== accounts.positive_expiry_project,
    "The positive-expiry lab's retired cases are consumed by the first selected project; select one project (--project=mobile) on a fresh lab.",
  );
  test.setTimeout(60_000);
  await signIn(page);
  async function openDependencies() {
    await settings(page);
    const sources = page.getByRole("region", {
      name: "Synthetic source review",
    });
    await sources
      .getByRole("button", { name: /Review source metadata-v1-failures/ })
      .click();
    const summary = sources.getByText("Positive evidence dependencies", {
      exact: true,
    });
    await summary.focus();
    await page.keyboard.press("Enter");
    return sources;
  }
  const sources = await openDependencies();
  await expect(
    sources.getByText("Retention period elapsed", { exact: true }),
  ).toBeVisible();
  const review = sources.getByRole("button", {
    name: "Review evidence expiry",
    exact: true,
  });
  await review.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", {
    name: "Approve positive evidence expiry",
  });
  await expect(dialog.getByRole("heading")).toBeFocused();
  await accessible(page);
  const confirmed = dialog.getByLabel(
    "I approve expiry for these reviewed sources, alerts and investigations.",
  );
  const approve = dialog.getByRole("button", {
    name: "Approve evidence expiry",
    exact: true,
  });
  const submissions: string[] = [];
  await page.route("**/positive-evidence/expiry", async (route) => {
    submissions.push(route.request().postDataJSON().operation_id);
    const accepted = await route.fetch({ maxRetries: 0 });
    expect(accepted.status()).toBe(200);
    await route.abort();
  });
  await approve.click();
  await expect(confirmed).toBeFocused();
  expect(submissions).toHaveLength(0);
  await confirmed.check();
  await approve.click();
  await expect(
    dialog.getByRole("button", { name: "Refresh and review", exact: true }),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(
    sources.getByText("Positive evidence expiry recorded.", { exact: true }),
  ).toBeVisible();
  expect(submissions).toHaveLength(1);
  await expect(
    sources.getByText(submissions[0], { exact: true }),
  ).toBeVisible();
  await expect(sources.locator("details > div[tabindex='-1']")).toBeFocused();
  await accessible(page);

  await page.reload();
  const reopened = await openDependencies();
  await expect(
    reopened.getByText("Positive evidence expiry recorded.", { exact: true }),
  ).toBeVisible();
  await expect(
    reopened.getByText(submissions[0], { exact: true }),
  ).toBeVisible();
  await expect(
    reopened.getByRole("button", {
      name: "Review evidence expiry",
      exact: true,
    }),
  ).toHaveCount(0);
  expect(submissions).toHaveLength(1);

  async function openRemoval(current: typeof reopened) {
    const summary = current.getByText("Evidence removal", { exact: true });
    await summary.focus();
    await page.keyboard.press("Enter");
  }
  await openRemoval(reopened);
  const reviewRemoval = reopened.getByRole("button", {
    name: "Review evidence removal",
  });
  await reviewRemoval.focus();
  await page.keyboard.press("Enter");
  const erasure = page.getByRole("dialog", {
    name: "Authorize positive evidence removal",
  });
  await expect(erasure.getByRole("heading")).toBeFocused();
  await expect(
    erasure.getByText("Alert matches", { exact: true }),
  ).toBeVisible();
  await accessible(page);

  const authorized = erasure.getByRole("button", {
    name: "Authorize evidence removal",
  });
  const consent = erasure.getByLabel(
    "I authorize permanent removal of the exact evidence rows listed.",
  );
  const removals: string[] = [];
  await page.route(
    "**/retention-positive-expiries/*/erasure",
    async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      removals.push(route.request().postDataJSON().operation_id);
      const accepted = await route.fetch({ maxRetries: 0 });
      expect(accepted.status()).toBe(200);
      await route.abort();
    },
  );
  await authorized.click();
  await expect(consent).toBeFocused();
  expect(removals).toHaveLength(0);
  await consent.check();
  await authorized.click();
  await erasure
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(erasure).toHaveCount(0);
  await expect(
    reopened.getByText("Removal authorized.", { exact: true }),
  ).toBeVisible();
  await expect(reopened.getByText(removals[0], { exact: true })).toBeVisible();
  expect(removals).toHaveLength(1);
  await accessible(page);

  await page.reload();
  const afterRemoval = await openDependencies();
  await openRemoval(afterRemoval);
  await expect(
    afterRemoval.getByText("Removal authorized.", { exact: true }),
  ).toBeVisible();
  await expect(
    afterRemoval.getByText(removals[0], { exact: true }),
  ).toBeVisible();
  await expect(
    afterRemoval.getByRole("button", { name: "Review evidence removal" }),
  ).toHaveCount(0);
  expect(removals).toHaveLength(1);
});

test("administrator approves and disables the positive evidence period separately", async ({
  page,
}) => {
  test.skip(
    Boolean(accounts.positive_expiry_scenarios),
    "The --positive-expiry-scenarios lab seeds a one-day positive period; this test needs the default disabled period.",
  );
  await signIn(page);
  await settings(page);
  const panel = page.getByRole("region", {
    name: "Positive evidence retention",
    exact: true,
  });
  const editorButton = panel.getByRole("button", {
    name: "Edit positive evidence policy",
  });
  const before = await (await page.request.get(policyPath)).json();
  expect(before.positive_evidence_days).toBeNull();

  async function approve(days: string | null) {
    await editorButton.click();
    const dialog = page.getByRole("dialog", {
      name: "Edit positive evidence policy",
    });
    const enable = dialog.getByLabel(
      "Enable positive evidence retention period",
    );
    await enable.setChecked(days !== null);
    if (days !== null)
      await dialog.getByLabel("Retention period in days").fill(days);
    await dialog
      .getByLabel("Approval rationale")
      .fill("Reviewed synthetic positive evidence period");
    await dialog.getByRole("button", { name: "Review policy change" }).click();
    await expect(
      dialog.getByRole("heading", { name: "Review policy change" }),
    ).toBeFocused();
    await expect(
      dialog.getByText(/This approval records a period/),
    ).toBeVisible();
    await dialog.getByLabel("I approve this retention policy.").check();
    await dialog
      .getByRole("button", { name: "Approve retention policy", exact: true })
      .click();
    await expect(dialog).toHaveCount(0);
  }

  await expect(panel.getByText("Disabled", { exact: true })).toBeVisible();
  await approve("17");
  await expect(panel.getByText("17 days", { exact: true })).toBeVisible();
  await accessible(page);
  const accepted = await (await page.request.get(policyPath)).json();
  expect(accepted.version).toBe(before.version + 1);
  expect(accepted.positive_evidence_days).toBe(17);
  for (const field of [
    "completed_source_days",
    "expired_session_days",
    "revoked_credential_days",
    "heartbeat_diagnostics_days",
    "closed_investigation_days",
  ])
    expect(accepted[field]).toBe(before[field]);
  const sources = page.getByRole("region", { name: "Synthetic source review" });
  await sources
    .getByRole("button", { name: /Review source metadata-v1-failures/ })
    .click();
  await sources
    .getByText("Positive evidence dependencies", { exact: true })
    .click();
  await expect(
    sources.getByText("An investigation still depends on evidence", {
      exact: true,
    }),
  ).toBeVisible();
  await approve(null);
  await expect(panel.getByText("Disabled", { exact: true })).toBeVisible();
  await expect(
    sources.getByText("Positive evidence retention is disabled", {
      exact: true,
    }),
  ).toBeVisible();
  const disabled = await (await page.request.get(policyPath)).json();
  expect(disabled.version).toBe(accepted.version + 1);
  expect(disabled.positive_evidence_days).toBeNull();
});

test("administrator approves a configuration period and reads it in revision history", async ({
  page,
}) => {
  await signIn(page);
  await settings(page);
  const panel = page.getByRole("region", {
    name: "Configuration revision retention",
  });
  await expect(panel.getByText("Disabled", { exact: true })).toBeVisible();
  const before = await (await page.request.get(policyPath)).json();

  async function approve(days: string | null) {
    const edit = panel.getByRole("button", {
      name: "Edit configuration retention policy",
    });
    await expect(edit).toBeEnabled();
    await edit.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", {
      name: "Edit configuration retention policy",
    });
    await dialog
      .getByLabel("Enable configuration revision retention period")
      .setChecked(days !== null);
    if (days !== null) {
      await dialog.getByLabel("Retention period in days").fill(days);
    }
    await dialog
      .getByLabel("Approval rationale")
      .fill("Reviewed synthetic configuration revision period");
    await dialog.getByRole("button", { name: "Review policy change" }).click();
    await expect(
      dialog.getByRole("heading", { name: "Review policy change" }),
    ).toBeFocused();
    await expect(
      dialog.getByText(/Evidence and replay dependencies still apply/),
    ).toBeVisible();
    await dialog.getByLabel("I approve this retention policy.").check();
    await dialog
      .getByRole("button", { name: "Approve retention policy", exact: true })
      .click();
    await expect(dialog).toHaveCount(0);
  }

  await approve("45");
  await expect(panel.getByText("45 days", { exact: true })).toBeVisible();
  const accepted = await (await page.request.get(policyPath)).json();
  expect(accepted.version).toBe(before.version + 1);
  expect(accepted.configuration_revision_days).toBe(45);
  expect(accepted.positive_evidence_days).toBe(before.positive_evidence_days);
  expect(accepted.completed_source_days).toBe(before.completed_source_days);

  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Devices", exact: true })
    .click();
  await page.getByRole("button", { name: "Review DEV-PM-01" }).click();
  const expand = page.getByText("Review mapping revision v1 retention", {
    exact: true,
  });
  await expand.focus();
  await page.keyboard.press("Enter");
  const revision = page.getByRole("region", {
    name: "mapping revision v1 retention review",
  });
  await expect(
    revision.getByText("Awaiting effective supersession", { exact: true }),
  ).toBeVisible();
  await expect(revision.getByText("45", { exact: true })).toBeVisible();
  await expect(
    revision.getByText("Stored identity candidate", { exact: true }),
  ).toBeVisible();
  await accessible(page);

  await settings(page);
  await approve(null);
  await expect(panel.getByText("Disabled", { exact: true })).toBeVisible();
  const disabled = await (await page.request.get(policyPath)).json();
  expect(disabled.version).toBe(accepted.version + 1);
  expect(disabled.configuration_revision_days).toBeNull();
});

test("administrator reviews and records separate identity periods", async ({
  page,
}) => {
  test.setTimeout(60_000);
  await signIn(page);
  await settings(page);
  const panel = page.getByRole("region", {
    name: "Identity retention periods",
  });
  const before = await (await page.request.get(policyPath)).json();
  expect(before.archived_device_days).toBeNull();
  expect(before.completed_source_identity_days).toBeNull();

  async function approve(kind: "device" | "source", days: string | null) {
    const title =
      kind === "device"
        ? "Edit archived device period"
        : "Edit source identity period";
    const enable =
      kind === "device"
        ? "Enable archived device identity period"
        : "Enable completed source identity period";
    const edit = panel.getByRole("button", { name: title });
    await expect(edit).toBeEnabled();
    await edit.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: title });
    await dialog.getByLabel(enable).setChecked(days !== null);
    if (days !== null)
      await dialog.getByLabel("Retention period in days").fill(days);
    await dialog
      .getByLabel("Approval rationale")
      .fill("Reviewed synthetic identity period");
    await dialog.getByRole("button", { name: "Review policy change" }).click();
    await expect(
      dialog.getByRole("heading", { name: "Review policy change" }),
    ).toBeFocused();
    await dialog.getByLabel("I approve this retention policy.").check();
    await dialog
      .getByRole("button", { name: "Approve retention policy", exact: true })
      .click();
    await expect(dialog).toHaveCount(0);
  }

  await approve("device", "14");
  await expect(panel.getByText("14 days", { exact: true })).toBeVisible();
  // Each period is its own fact row; the others stay disabled while one is set.
  await expect(
    panel
      .locator("div")
      .filter({
        has: page.getByText("Completed source identity", { exact: true }),
      })
      .getByText("Disabled", { exact: true }),
  ).toBeVisible();
  await approve("source", "28");
  await expect(panel.getByText("28 days", { exact: true })).toBeVisible();
  const enabled = await (await page.request.get(policyPath)).json();
  expect(enabled.archived_device_days).toBe(14);
  expect(enabled.completed_source_identity_days).toBe(28);
  expect(enabled.completed_source_days).toBe(before.completed_source_days);

  const sources = page.getByRole("region", { name: "Synthetic source review" });
  await sources
    .getByRole("button", { name: /Review source metadata-v1-failures/ })
    .click();
  await sources
    .getByText("Review source identity dependencies", { exact: true })
    .click();
  const review = sources.getByRole("region", {
    name: "Source identity dependency review",
  });
  await expect(
    review.getByText("Identity retention period has not elapsed", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(review.getByText("Period ends", { exact: true })).toBeVisible();
  await expect(
    review.getByText("Review fingerprint", { exact: true }),
  ).toBeVisible();
  await expect(review.getByText(/^[a-f0-9]{64}$/)).toBeVisible();
  await expect(
    review.getByText("Retained event evidence", { exact: true }),
  ).toBeVisible();
  await accessible(page);

  await approve("device", null);
  await approve("source", null);
  const restored = await (await page.request.get(policyPath)).json();
  expect(restored.archived_device_days).toBeNull();
  expect(restored.completed_source_identity_days).toBeNull();
  expect(restored.completed_source_days).toBe(before.completed_source_days);
  await expect(
    review.getByText("Identity retention period is disabled", { exact: true }),
  ).toBeVisible();
  await expect(
    review.getByText("Review fingerprint", { exact: true }),
  ).toHaveCount(0);
});

test("a source with a closed retention run explains its identity dependencies", async ({
  page,
}, info) => {
  const lab = accounts.retention_cases[info.project.name];
  test.skip(
    !lab,
    "Use the owned --retention-scenarios lab, which seeds a retention run.",
  );
  await signIn(page);
  await settings(page);
  const sources = page.getByRole("region", { name: "Synthetic source review" });
  await sources
    .getByRole("button", { name: /View retention run for metadata-v1-normal/ })
    .first()
    .click();
  await sources
    .getByText("Review source identity dependencies", { exact: true })
    .click();
  const review = sources.getByRole("region", {
    name: "Source identity dependency review",
  });
  await expect(
    review.getByText("Replay closed by retention", { exact: true }),
  ).toBeVisible();
  await expect(
    review.getByText("Source completion receipt", { exact: true }),
  ).toBeVisible();
});

test("source approval reconciles the original reference after a lost response", async ({
  page,
}, info) => {
  const lab = accounts.retention_cases[info.project.name];
  test.skip(!lab, "Use the owned --retention-scenarios lab for live cleanup.");
  await signIn(page);
  await settings(page);
  const sources = page.getByRole("region", { name: "Synthetic source review" });
  await sources
    .getByRole("button", { name: /Review source metadata-v1-failures/ })
    .click();
  await expect(
    sources.getByText("Retained evidence protects this source"),
  ).toBeVisible();
  await expect(
    sources.getByRole("button", { name: "Review source cleanup" }),
  ).toHaveCount(0);
  await sources
    .getByRole("button", {
      name: "Review source metadata-v1-normal " + lab.eligible,
      exact: true,
    })
    .click();
  await expect(
    sources.getByRole("heading", { name: "Source eligibility" }),
  ).toBeFocused();
  await sources
    .getByRole("button", { name: "Review source cleanup", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Approve source cleanup" });
  await expect(dialog.getByText(lab.eligible, { exact: true })).toBeVisible();
  await expect(
    dialog.getByText(/immediately and permanently expires/),
  ).toBeVisible();
  let posts = 0;
  let originalId = "";
  await page.route("**" + runPath, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    posts += 1;
    originalId = route.request().postDataJSON().operation_id;
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    await route.abort("failed");
  });
  await dialog
    .getByRole("button", { name: "Approve cleanup", exact: true })
    .click();
  expect(posts).toBe(0);
  await dialog
    .getByLabel("I approve permanent expiry and cleanup for this source.")
    .check();
  await dialog
    .getByRole("button", { name: "Approve cleanup", exact: true })
    .click();
  await expect(
    dialog.getByText("The response was not confirmed."),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(
    sources.getByText("Awaiting worker", { exact: true }),
  ).toBeVisible();
  await expect(sources.getByText(originalId, { exact: true })).toBeVisible();
  await expect(sources.getByText("0 of 9", { exact: true })).toBeVisible();
  await expect(
    sources.getByText("Rows removed", { exact: true }),
  ).toBeVisible();
  expect(posts).toBe(1);
  const observed = await page.request.get(
    "/api/v1/retention-candidates/" + lab.eligible,
  );
  expect((await observed.json()).reason).toBe("already_expired");
  await accessible(page);
});

test("failed source retry verifies the version and preserves the prior expiry", async ({
  page,
}, info) => {
  const lab = accounts.retention_cases[info.project.name];
  test.skip(!lab, "Use the owned --retention-scenarios lab for live retry.");
  await signIn(page);
  await settings(page);
  const sources = page.getByRole("region", { name: "Synthetic source review" });
  await sources
    .getByRole("button", {
      name: "View retention run for metadata-v1-normal " + lab.failed,
      exact: true,
    })
    .click();
  await expect(
    sources.getByText("The worker reached its attempt limit.", {
      exact: false,
    }),
  ).toBeVisible();
  const before = await (await page.request.get(runPath + "/" + lab.run)).json();
  await sources
    .getByRole("button", { name: "Review retry", exact: true })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Retry source cleanup",
    exact: true,
  });
  await expect(dialog.getByText(lab.run, { exact: true })).toBeVisible();
  await dialog.getByLabel("I approve retrying this failed run.").check();
  const accepted = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === runPath + "/" + lab.run + "/retry",
  );
  await dialog
    .getByRole("button", { name: "Retry cleanup", exact: true })
    .click();
  const response = await accepted;
  expect(response.status()).toBe(200);
  const after = await response.json();
  expect(response.request().postDataJSON()).toEqual({
    expected_version: before.version,
  });
  expect(after.fenced_at).toBe(before.fenced_at);
  expect(after.counts).toEqual(before.counts);
  await expect(
    sources.getByText("Awaiting worker", { exact: true }),
  ).toBeVisible();
  await expect(
    sources.getByRole("button", { name: "Review retry", exact: true }),
  ).toHaveCount(0);
  await sources
    .getByRole("button", { name: "Return to sources", exact: true })
    .click();
  await expect(
    sources.getByRole("heading", { name: "Synthetic sources", exact: true }),
  ).toBeFocused();
});

const batchCases = [
  {
    subject: "expired browser sessions",
    panel: "Browser session retention",
    editor: "Edit browser-session policy",
    enable: "Enable expired browser-session retention",
    field: "expired_session_days",
    preview: "/api/v1/retention-sessions",
    runs: "/api/v1/retention-session-runs",
    review: "Review session cleanup",
    approve: "Approve session cleanup",
    consent: "I approve permanent removal of this batch of expired sessions.",
    receipt: "Session cleanup receipt",
    lookup: "Find a cleanup receipt",
    count: "Sessions removed",
    countField: "sessions_removed",
  },
  {
    subject: "revoked sensor proofs",
    panel: "Revoked sensor proof retention",
    editor: "Edit sensor proof policy",
    enable: "Enable revoked sensor proof retention",
    field: "revoked_credential_days",
    preview: "/api/v1/retention-credentials",
    runs: "/api/v1/retention-credential-runs",
    review: "Review sensor proof erasure",
    approve: "Approve sensor proof erasure",
    consent:
      "I approve permanent erasure of this batch of revoked credential proofs.",
    receipt: "Sensor proof erasure receipt",
    lookup: "Find a proof erasure receipt",
    count: "Credential proofs erased",
    countField: "proofs_erased",
  },
  {
    subject: "historical heartbeat diagnostics",
    panel: "Heartbeat diagnostic retention",
    editor: "Edit heartbeat diagnostic policy",
    enable: "Enable historical heartbeat diagnostic retention",
    field: "heartbeat_diagnostics_days",
    preview: "/api/v1/retention-heartbeats",
    runs: "/api/v1/retention-heartbeat-runs",
    review: "Review heartbeat diagnostic erasure",
    approve: "Approve heartbeat diagnostic erasure",
    consent:
      "I approve permanent erasure of diagnostics from this batch of historical heartbeats.",
    receipt: "Heartbeat diagnostic erasure receipt",
    lookup: "Find a heartbeat erasure receipt",
    count: "Heartbeats with diagnostics erased",
    countField: "diagnostics_erased",
  },
] as const;

for (const batch of batchCases) {
  test(`clears ${batch.subject} through one reviewed reference and confirms its receipt`, async ({
    page,
  }, info) => {
    test.skip(
      !accounts.retention_cases[info.project.name],
      "Use the owned retention lab for cleanup.",
    );
    await signIn(page);
    await settings(page);
    const panel = page.getByRole("region", { name: batch.panel });
    const before = await (await page.request.get(policyPath)).json();
    if (before[batch.field] === null) {
      await panel.getByRole("button", { name: batch.editor }).click();
      const editor = page.getByRole("dialog", {
        name: batch.editor,
      });
      await editor.getByLabel(batch.enable).check();
      await editor.getByLabel("Retention period in days").fill("1");
      await editor
        .getByLabel("Approval rationale")
        .fill("Fictional reviewed retention period");
      await editor
        .getByRole("button", { name: "Review policy change" })
        .click();
      await expect(
        editor.getByRole("heading", { name: "Review policy change" }),
      ).toBeFocused();
      await editor.getByLabel("I approve this retention policy.").check();
      await editor
        .getByRole("button", { name: "Approve retention policy" })
        .click();
      await expect(editor).toHaveCount(0);
    }
    const after = await (await page.request.get(policyPath)).json();
    for (const field of [
      "completed_source_days",
      "expired_session_days",
      "revoked_credential_days",
      "heartbeat_diagnostics_days",
    ]) {
      if (field !== batch.field) expect(after[field]).toBe(before[field]);
    }
    expect(after[batch.field]).toBe(1);
    const preview = await (await page.request.get(batch.preview)).json();
    expect(preview.eligible_in_next_batch).toBeGreaterThan(0);

    const attempts: string[] = [];
    await page.route("**" + batch.runs, async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      attempts.push(route.request().postDataJSON().operation_id);
      if (attempts.length > 1) {
        const response = await route.fetch();
        expect(response.status()).toBe(200);
      }
      await route.abort("failed");
    });
    const review = panel.getByRole("button", {
      name: batch.review,
      exact: true,
    });
    await review.click();
    const dialog = page.getByRole("dialog", { name: batch.approve });
    const approve = dialog.getByRole("button", {
      name: batch.approve,
      exact: true,
    });
    await approve.click();
    expect(attempts).toHaveLength(0);
    await accessible(page);

    async function approveAndReconcile() {
      await dialog.getByLabel(batch.consent).check();
      await approve.click();
      await expect(
        dialog.getByText("The response was not confirmed."),
      ).toBeVisible();
      await dialog.getByRole("button", { name: "Refresh and review" }).click();
    }
    await approveAndReconcile();
    await expect(panel.getByText(/no recorded receipt yet/)).toBeVisible();
    await expect(review).toHaveCount(0);
    expect(attempts).toHaveLength(1);

    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Overview", exact: true })
      .click();
    await settings(page);
    await expect(panel.getByText(attempts[0], { exact: true })).toBeVisible();
    await panel.getByRole("button", { name: "Review same approval" }).click();
    await expect(dialog.getByText(attempts[0], { exact: true })).toBeVisible();
    await approveAndReconcile();
    await expect(
      panel.getByRole("heading", { name: batch.receipt }),
    ).toBeFocused();
    await expect(panel.getByText(batch.count, { exact: true })).toBeVisible();
    const observed = await page.request.get(batch.runs + "/" + attempts[0]);
    expect(observed.status()).toBe(200);
    expect((await observed.json())[batch.countField]).toBe(
      preview.eligible_in_next_batch,
    );
    expect(attempts).toEqual([attempts[0], attempts[0]]);
    expect((await page.request.get("/api/v1/auth/me")).status()).toBe(200);
    await accessible(page);

    await page.reload();
    await settings(page);
    await panel.getByText(batch.lookup, { exact: true }).click();
    await panel.getByLabel("Cleanup approval reference").fill(attempts[0]);
    await panel
      .getByRole("button", { name: "Look up receipt", exact: true })
      .click();
    await expect(panel.getByText(attempts[0], { exact: true })).toBeVisible();
    await expect(panel.getByText(batch.count, { exact: true })).toBeVisible();
    expect(attempts).toHaveLength(2);
    await accessible(page);
  });
}

test("reviews the closed investigation period and recovers the retired case after a lost response", async ({
  page,
}, info) => {
  test.skip(
    !accounts.retention_cases[info.project.name],
    "Requires historical synthetic cases in the retention lab.",
  );
  await signIn(page);
  await settings(page);
  const panel = page.getByRole("region", {
    name: "Closed investigation retention",
    exact: true,
  });
  const policy = await (await page.request.get(policyPath)).json();
  if (policy.closed_investigation_days !== 1) {
    await panel
      .getByRole("button", { name: "Edit investigation policy" })
      .click();
    const dialog = page.getByRole("dialog", {
      name: "Edit investigation policy",
    });
    await dialog.getByLabel("Enable closed investigation retention").check();
    await dialog.getByLabel("Retention period in days").fill("1");
    await dialog
      .getByLabel("Approval rationale")
      .fill("Review synthetic investigation retirement");
    await dialog.getByRole("button", { name: "Review policy change" }).click();
    await dialog.getByLabel("I approve this retention policy.").check();
    await dialog
      .getByRole("button", { name: "Approve retention policy" })
      .click();
    await expect(dialog).toBeHidden();
  }
  await expect(panel.getByText("1 day", { exact: true })).toBeVisible();
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Incidents", exact: true })
    .click();
  const title = "Fictional " + info.project.name + " retirement review";
  await page
    .getByRole("combobox", { name: "Record type", exact: true })
    .selectOption("manual");
  await page
    .getByRole("button", { name: "Apply incidents filters", exact: true })
    .click();
  await page
    .getByRole("button", {
      name: "Review investigation: " + title,
      exact: true,
    })
    .click();
  await page
    .getByRole("button", {
      name: "Review investigation retirement",
      exact: true,
    })
    .click();
  const screen = page.getByRole("region", {
    name: "Investigation retirement",
    exact: true,
  });
  await expect(
    screen.getByText("Eligible for retirement", { exact: true }),
  ).toBeVisible();
  const trigger = screen.getByRole("button", {
    name: "Review content removal",
  });
  await trigger.click();
  const dialog = page.getByRole("dialog", {
    name: "Retire investigation content",
  });
  const consent = dialog.getByLabel(
    "I approve permanent removal of this investigation’s human-authored content.",
  );
  await expect(consent).not.toBeChecked();
  await dialog
    .getByRole("button", { name: "Retire content", exact: true })
    .click();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await trigger.click();
  await accessible(page);
  const titleHeading = dialog.getByRole("heading", {
    name: "Retire investigation content",
  });
  await expect(titleHeading).toBeFocused();
  await expect(titleHeading).toBeInViewport();
  await dialog.screenshot({
    path: info.outputPath("retirement-approval.png"),
    scale: "css",
  });
  const writes: unknown[] = [];
  let operation = "",
    incident = "";
  await page.route(/\/retention-expiry\?kind=manual$/, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    writes.push(route.request().postDataJSON());
    if (writes.length === 1) return route.abort("failed");
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const data = await response.json();
    operation = data.operation_id;
    incident = data.incident_id;
    return route.abort("failed");
  });
  await consent.check();
  await dialog
    .getByRole("button", { name: "Retire content", exact: true })
    .click();
  await dialog
    .getByRole("button", { name: "Close and review records" })
    .click();
  await screen
    .getByRole("button", { name: "Review exact retry", exact: true })
    .click();
  await expect(consent).not.toBeChecked();
  await consent.check();
  await dialog
    .getByRole("button", { name: "Retire content", exact: true })
    .click();
  await dialog
    .getByRole("button", { name: "Close and review records" })
    .click();
  await expect(
    screen.getByRole("heading", { name: "Retirement receipt", exact: true }),
  ).toBeVisible();
  await expect(
    screen.getByText(operation, { exact: true }).first(),
  ).toBeVisible();
  expect(writes).toHaveLength(2);
  expect(writes[1]).toEqual(writes[0]);
  await accessible(page);
  await screen.screenshot({
    path: info.outputPath("retirement-receipt.png"),
    scale: "css",
  });
  await settings(page);
  await panel.getByText("Find a retirement receipt", { exact: true }).click();
  await panel
    .getByRole("combobox", { name: "Investigation type", exact: true })
    .selectOption("manual");
  await panel
    .getByLabel("Investigation reference", { exact: true })
    .fill(incident);
  await panel
    .getByLabel("Retirement operation reference", { exact: true })
    .fill(operation);
  await panel
    .getByRole("button", { name: "Look up retirement receipt" })
    .click();
  await expect(
    panel.getByRole("heading", { name: "Retirement receipt", exact: true }),
  ).toBeVisible();
  await expect(
    panel.getByText(operation, { exact: true }).first(),
  ).toBeVisible();
  await accessible(page);
  expect(
    (
      await page.request.get("/api/v1/incidents/" + incident + "?kind=manual")
    ).status(),
  ).toBe(404);
});
