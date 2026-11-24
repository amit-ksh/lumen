import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { openSignIn, test, expect, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };

async function signIn(page: Page) {
  const actor = await actorFor(page, "admin");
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
async function openAudit(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Audit", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Audit history", exact: true }),
  ).toBeVisible();
  return page.getByLabel("Audit anchor status", { exact: true });
}
const hash = "a".repeat(64);
function anchored(state: string) {
  return {
    status: {
      state,
      anchor_count: 2,
      anchored_sequence: "7",
      anchored_at: "2026-11-05T12:00:00Z",
      retain_until: "2026-11-06T12:00:00Z",
      events_since_anchor: state === "behind" ? "3" : "0",
      custody: "local_lab_not_independent",
    },
    items: [2, 1].map((index) => ({
      anchor_index: index,
      last_sequence: String(index * 3 + 1),
      last_hash: hash,
      object_key: `anchors/synthetic/0000000${index}.json`,
      object_version: `version-${index}`,
      retain_until: "2026-11-06T12:00:00Z",
      anchored_at: "2026-11-05T12:00:00Z",
      signature_key_id: "0123456789abcdef",
    })),
  };
}

test("an unanchored tenant shows the local-lab anchor status and is accessible", async ({
  page,
}) => {
  await signIn(page);
  const status = await openAudit(page);
  await expect(status).toContainText("Local lab; independent custody gated");
  await expect(status.getByRole("status")).toHaveText(
    "No anchor has been recorded for this tenant.",
  );
  await expect(status).toContainText("Anchors recorded");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

for (const state of ["current", "behind", "truncated", "mismatch"] as const) {
  test(`anchor state ${state} is explained without implying a device compromise`, async ({
    page,
  }) => {
    await page.route("**/api/v1/audit/anchors", (route) =>
      route.fulfill({ json: anchored(state) }),
    );
    await signIn(page);
    const status = await openAudit(page);
    await expect(status).toContainText("Latest anchored sequence");
    await expect(status).toContainText("7");
    const text = (await status.getByRole("status").textContent()) ?? "";
    expect(text.length).toBeGreaterThan(10);
    if (state === "truncated" || state === "mismatch")
      await expect(status).toContainText("does not establish a medical-device");
    expect(await status.textContent()).not.toMatch(
      /disconnect|disable|remove/i,
    );
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}

test("an anchor read failure leaves the local chain check available", async ({
  page,
}) => {
  await page.route("**/api/v1/audit/anchors", (route) =>
    route.fulfill({
      status: 503,
      json: { error: { code: "unavailable", message: "Unavailable" } },
    }),
  );
  await signIn(page);
  const status = await openAudit(page);
  await expect(status.getByRole("alert")).toContainText(
    "Anchor status is unavailable.",
    { timeout: 30_000 },
  );
  await expect(
    page.getByRole("region", { name: "Local audit verification", exact: true }),
  ).toBeVisible();
});
