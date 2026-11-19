import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { actorFor, expect, openSignIn, test, type Page } from "./fixture";

type Account = { username: string; password: string };
const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  authorities: Record<string, Account>;
};
const root = "/api/v1/saved-filters";
const runs = root + "/retention/runs";
const approvalName =
  "I approve permanent removal of one batch of my eligible saved filters.";

async function signIn(page: Page, actor: Account) {
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}

async function personal(
  page: Page,
  section: "Alerts" | "Incidents" | "Network events" = "Alerts",
) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: section, exact: true })
    .click();
  await page
    .getByRole("button", { name: "Saved filter retention", exact: true })
    .click();
  return page.getByRole("region", { name: "Personal retention", exact: true });
}

async function enablePeriod(page: Page) {
  await page
    .getByRole("button", { name: "Edit saved filter period", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Edit saved filter period" });
  await dialog.getByLabel("Enable saved filter retention").check();
  await dialog.getByLabel("Saved filter retention days").fill("1");
  await dialog.getByRole("button", { name: "Review filter period" }).click();
  await dialog
    .getByLabel("I approve this saved filter retention period.")
    .check();
  await dialog
    .getByRole("button", { name: "Save filter period", exact: true })
    .click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText("1 day", { exact: true })).toBeVisible();
}

async function review(page: Page) {
  await page.getByRole("button", { name: "Review filter cleanup" }).click();
  return page.getByRole("dialog", { name: "Approve saved filter cleanup" });
}

async function accessible(page: Page) {
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map(({ id }) => id),
  ).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
}

async function lookup(page: Page, reference: string) {
  await page
    .getByLabel("Filter cleanup approval reference", { exact: true })
    .fill(reference);
  await page
    .getByRole("button", { name: "Look up filter receipt", exact: true })
    .click();
}

test("viewer approves one private batch and finds its receipt from another saved-filter view", async ({
  page,
}, info) => {
  const actor = accounts.authorities[info.project.name + "-owner"];
  test.skip(!actor, "Requires the disposable retention scenarios");
  await signIn(page, actor);
  const view = await personal(page);
  await expect(view.getByText("Disabled", { exact: true })).toBeVisible();
  await expect(
    view.getByRole("button", { name: "Review filter cleanup" }),
  ).toHaveCount(0);
  const requestPath = "**" + runs;
  let sent = 0;
  await page.route(requestPath, async (route) => {
    if (route.request().method() === "POST") sent++;
    await route.continue();
  });
  await enablePeriod(page);
  expect(sent).toBe(0);
  const dialog = await review(page);
  await expect(
    dialog.getByText("Alerts and incidents", { exact: true }),
  ).toBeVisible();
  await accessible(page);
  await expect(
    dialog.getByRole("button", { name: "Approve filter cleanup", exact: true }),
  ).toBeInViewport();
  await dialog.screenshot({
    path: "artifacts/checkpoint147-approval-" + info.project.name + ".png",
  });
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(
    view.getByRole("button", { name: "Review filter cleanup" }),
  ).toBeFocused();
  expect(sent).toBe(0);
  await review(page);
  const approve = dialog.getByRole("button", {
    name: "Approve filter cleanup",
    exact: true,
  });
  await approve.click();
  expect(sent).toBe(0);
  await dialog.getByLabel(approvalName).check();
  const waiting = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === runs &&
      response.request().method() === "POST",
  );
  await approve.click();
  const approved = await waiting;
  expect(approved.status()).toBe(200);
  const receipt = await approved.json();
  expect(receipt.filters_removed).toBe(2);
  expect(
    await page.request
      .get(runs + "/" + receipt.id)
      .then((response) => response.status()),
  ).toBe(200);
  await expect(
    view.getByRole("heading", { name: "Saved filter cleanup receipt" }),
  ).toBeFocused();
  await expect(
    view.getByText("No saved filters are eligible.", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("option", { name: "Fictional old alert filter" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("option", { name: "Fictional recent alert filter" }),
  ).toHaveCount(1);
  const incidents = await personal(page, "Incidents");
  await lookup(page, receipt.id);
  await expect(
    incidents.getByText("Filters removed", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("option", { name: "Fictional old incident filter" }),
  ).toHaveCount(0);
  await incidents
    .getByRole("button", { name: "Edit saved filter period" })
    .click();
  const policy = page.getByRole("dialog", { name: "Edit saved filter period" });
  await policy.getByLabel("Enable saved filter retention").uncheck();
  await policy.getByRole("button", { name: "Review filter period" }).click();
  await policy
    .getByLabel("I approve this saved filter retention period.")
    .check();
  await policy
    .getByRole("button", { name: "Save filter period", exact: true })
    .click();
  await expect(incidents.getByText("Disabled", { exact: true })).toBeVisible();
  await expect(
    incidents.getByText("Filters removed", { exact: true }),
  ).toBeVisible();
  expect(sent).toBe(1);
  await accessible(page);
});

test("uncertain approval survives navigation and retries only the reviewed reference", async ({
  page,
}, info) => {
  const actor = accounts.authorities[info.project.name + "-receipt"];
  test.skip(!actor, "Requires the disposable retention scenarios");
  await signIn(page, actor);
  await personal(page, "Network events");
  await enablePeriod(page);
  const attempts: string[] = [];
  let recordedId = "";
  await page.route("**" + runs, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const { operation_id } = route.request().postDataJSON() as {
      operation_id: string;
    };
    attempts.push(operation_id);
    if (attempts.length === 2) {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      recordedId = (await response.json()).id;
    }
    await route.abort("failed");
  });
  const dialog = await review(page);
  await expect(
    dialog.getByText("Alerts, incidents and network events", { exact: true }),
  ).toBeVisible();

  async function approveWithLostReply() {
    await dialog.getByLabel(approvalName).check();
    await dialog
      .getByRole("button", { name: "Approve filter cleanup", exact: true })
      .click();
    await expect(
      dialog.getByText("The response was not confirmed.", { exact: true }),
    ).toBeVisible();
    await dialog
      .getByRole("button", { name: "Close and review records" })
      .click();
  }
  await approveWithLostReply();
  const view = await personal(page, "Incidents");
  await expect(
    view.getByRole("button", { name: "Review same filter approval" }),
  ).toBeVisible();
  await expect(
    view.getByRole("button", { name: "Review filter cleanup", exact: true }),
  ).toHaveCount(0);
  expect(attempts).toHaveLength(1);
  await view
    .getByRole("button", { name: "Review same filter approval" })
    .click();
  await approveWithLostReply();
  await expect(
    view.getByText("Filters removed", { exact: true }),
  ).toBeVisible();
  expect(recordedId).toHaveLength(36);
  expect(attempts).toEqual([recordedId, recordedId]);

  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await signIn(page, await actorFor(page, "viewer"));
  const other = await personal(page);
  await expect(other.getByText("Disabled", { exact: true })).toBeVisible();
  await expect(
    other.getByRole("heading", { name: "Saved filter cleanup receipt" }),
  ).toHaveCount(0);
  await lookup(page, recordedId);
  await expect(
    other.getByText("The requested resource is unavailable."),
  ).toBeVisible();
  await expect(other.getByText("Filters removed", { exact: true })).toHaveCount(
    0,
  );
  expect(attempts).toEqual([recordedId, recordedId]);
});

test("an invalid owner in a tenant preview never enables a write", async ({
  page,
}) => {
  await signIn(page, await actorFor(page, "viewer"));
  await page.route("**" + root + "/retention/preview", async (route) => {
    const original = await route.fetch();
    expect(original.status()).toBe(200);
    await route.fulfill({
      response: original,
      json: { ...(await original.json()), owner_id: crypto.randomUUID() },
    });
  });
  const view = await personal(page);
  await expect(
    view.getByText("The service returned an unexpected response."),
  ).toBeVisible();
  await expect(
    view.getByRole("button", { name: "Edit saved filter period" }),
  ).toHaveCount(0);
  await expect(
    view.getByRole("button", { name: "Review filter cleanup" }),
  ).toHaveCount(0);
});
