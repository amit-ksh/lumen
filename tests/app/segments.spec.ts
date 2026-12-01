import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Locator } from "@playwright/test";
import { openSignIn, test, expect, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";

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
}
async function createSegment(page: Page, name: string) {
  const me = await page.request.get("/api/v1/auth/me");
  const csrf = (await me.json()).csrf_token as string;
  const created = await page.request.post("/api/v1/capture-segments", {
    headers: { Origin: origin, "X-CSRF-Token": csrf },
    data: {
      slug: "lifecycle-" + crypto.randomUUID(),
      name,
      capture_scope: "Synthetic fixture boundary; coverage is unverified.",
    },
  });
  expect(created.status()).toBe(201);
}
async function openSegments(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Capture segments", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Capture segments", exact: true }),
  ).toBeVisible();
}
/** Cards are keyset-paged by id, so walk the pages until the named card shows. */
async function card(page: Page, name: string): Promise<Locator> {
  const target = page.locator("article.segment-card").filter({
    has: page.getByRole("heading", { name, level: 3 }),
  });
  for (let pages = 0; pages < 20; pages++) {
    await expect(
      page.getByRole("heading", { name: "Configured capture scopes" }),
    ).toBeVisible();
    // Case-sensitive: segment slugs such as "loading-<uuid>" must not match.
    await expect(page.getByText(/^Loading/)).toHaveCount(0);
    if (await target.count()) return target;
    const next = page
      .getByRole("navigation", { name: "Capture segment pages", exact: true })
      .getByRole("button", { name: "Next page", exact: true });
    if (await next.isDisabled()) break;
    await next.click();
  }
  return target;
}
async function accessible(page: Page) {
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map((v) => ({
      id: v.id,
      targets: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test("administrator edits, archives and restores a segment with revision history", async ({
  page,
}) => {
  await signIn(page, "admin");
  const name = "Lifecycle <b>lab</b> " + crypto.randomUUID().slice(0, 8);
  await createSegment(page, name);
  await openSegments(page);
  let segment = await card(page, name);
  await expect(segment).toBeVisible();
  await expect(segment.getByText("version 1")).toBeVisible();
  await accessible(page);

  // Edit
  await segment
    .getByRole("button", { name: "Edit segment " + name, exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("heading", { name: "Edit capture segment" }),
  ).toBeVisible();
  const renamed = name + " renamed";
  await dialog.getByLabel("Segment name", { exact: true }).fill(renamed);
  await dialog
    .getByLabel("Description", { exact: true })
    .fill("Fictional floor lab");
  await accessible(page);
  await dialog
    .getByRole("button", { name: "Save segment", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  segment = await card(page, renamed);
  await expect(segment.getByText("version 2")).toBeVisible();
  await expect(segment.getByText("Fictional floor lab")).toBeVisible();
  await expect(page.locator("b", { hasText: "lab" })).toHaveCount(0);

  // History
  await segment
    .getByRole("button", { name: "Revision history for " + renamed })
    .click();
  const history = segment.getByRole("region", {
    name: "Revision history for " + renamed,
  });
  await expect(history.getByText("v1 · Created")).toBeVisible();
  await expect(history.getByText("v2 · Edited")).toBeVisible();
  await accessible(page);

  // Archive needs a reason and a confirm
  await segment
    .getByRole("button", { name: "Archive segment " + renamed, exact: true })
    .click();
  const confirm = page.getByRole("dialog");
  await expect(
    confirm.getByRole("heading", { name: "Archive capture segment" }),
  ).toBeVisible();
  await confirm
    .getByLabel("Reason for archiving", { exact: true })
    .fill("Fictional lab decommissioned");
  await confirm
    .getByRole("button", { name: "Archive segment", exact: true })
    .click();
  await expect(confirm).toHaveCount(0);
  await page.reload();
  await signInAgainIfNeeded(page);
  await openSegments(page);
  await expect(
    page.locator("article.segment-card").filter({ hasText: renamed }),
  ).toHaveCount(0);
  await page.getByLabel("Show archived", { exact: true }).check();
  segment = await card(page, renamed);
  await expect(
    segment.getByText("Archived", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    segment.getByRole("button", { name: "Edit segment " + renamed }),
  ).toHaveCount(0);
  await accessible(page);

  // Restore
  await segment
    .getByRole("button", { name: "Restore segment " + renamed, exact: true })
    .click();
  const restore = page.getByRole("dialog");
  await restore
    .getByLabel("Reason for restoring", { exact: true })
    .fill("Fictional lab back in service");
  await restore
    .getByRole("button", { name: "Restore segment", exact: true })
    .click();
  await expect(restore).toHaveCount(0);
  segment = await card(page, renamed);
  await expect(
    segment.getByRole("button", { name: "Archive segment " + renamed }),
  ).toBeVisible();
});

async function signInAgainIfNeeded(page: Page) {
  // A reload restores the session cookie; wait for the shell rather than signing in again.
  await expect(
    page.getByRole("navigation", { name: "Main navigation", exact: true }),
  ).toBeVisible();
}

for (const role of ["analyst", "viewer"]) {
  test(`${role} sees segments and history without write controls`, async ({
    page,
  }) => {
    await signIn(page, role);
    await openSegments(page);
    await expect(
      page.getByRole("button", { name: "Create capture segment" }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: /^Edit segment/ }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: /^Archive segment/ }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: /^Restore segment/ }),
    ).toHaveCount(0);
    const first = page.locator("article.segment-card").first();
    await first.getByRole("button", { name: /^Revision history for/ }).click();
    await expect(
      first.getByRole("region", { name: /^Revision history for/ }),
    ).toBeVisible();
    await accessible(page);
  });
}
