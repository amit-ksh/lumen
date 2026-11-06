import { type Locator } from "@playwright/test";
import { expect, test, actorFor, type Page } from "./fixture";
import { readFileSync, writeFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  passwords: Record<string, string>;
};
const origin = "http://127.0.0.1:3100";
test.afterEach(async ({ page }, info) => {
  if (info.status === info.expectedStatus || page.isClosed()) return;
  const geometry = await page
    .evaluate(() => ({
      viewport: {
        width: innerWidth,
        clientWidth: document.documentElement.clientWidth,
        documentWidth: document.documentElement.scrollWidth,
        visualWidth: visualViewport?.width,
        viewportMeta: document
          .querySelector('meta[name="viewport"]')
          ?.getAttribute("content"),
        height: innerHeight,
        scale: visualViewport?.scale,
        offsetTop: visualViewport?.offsetTop,
        offsetLeft: visualViewport?.offsetLeft,
        scrollX,
        scrollY,
        pixelRatio: devicePixelRatio,
      },
      layout: [
        ...document.querySelectorAll(
          ".workspace, .workspace-body, .sidebar, .main-content, .topbar, .panel, .table-scroll, dialog, input, textarea",
        ),
      ]
        .slice(0, 40)
        .map((element) => {
          const box = element.getBoundingClientRect();
          const style = getComputedStyle(element);
          return {
            tag: element.tagName,
            className: element.className,
            rect: { x: box.x, y: box.y, width: box.width, height: box.height },
            width: style.width,
            minWidth: style.minWidth,
            boxSizing: style.boxSizing,
            overflowX: style.overflowX,
            fontSize: style.fontSize,
          };
        }),
      buttons: [...document.querySelectorAll("button")]
        .slice(0, 80)
        .map((button) => {
          const box = button.getBoundingClientRect();
          const hit = document.elementFromPoint(
            box.x + box.width / 2,
            box.y + box.height / 2,
          );
          return {
            rect: { x: box.x, y: box.y, width: box.width, height: box.height },
            disabled: button.disabled,
            hitTag: hit?.tagName,
            correctlyHit: hit === button || (!!hit && button.contains(hit)),
          };
        }),
    }))
    .catch(() => ({ unavailable: true }));
  writeFileSync(
    info.outputPath("geometry.json"),
    JSON.stringify(geometry, null, 2),
  );
});
async function signIn(
  page: Page,
  role: string,
  username?: string,
  password?: string,
) {
  const actor =
    username && password ? { username, password } : await actorFor(page, role);
  await page.goto("/");
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".overview-stats")).toBeVisible();
}
async function navigate(page: Page, name: string) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();
}
async function applyFilters(page: Page) {
  await page
    .locator("form")
    .getByRole("button", { name: /^Apply/ })
    .click();
}
async function save(page: Page) {
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("button", { name: "Save human action", exact: true })
    .click();
  await expect(dialog).not.toBeVisible();
}
async function createCase(page: Page, title: string) {
  await navigate(page, "Incidents");
  await page
    .getByRole("button", { name: "Create manual investigation", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Investigation title", { exact: true }).fill(title);
  await dialog
    .getByLabel("Human investigation summary", { exact: true })
    .fill("Human review of fictional lab metadata only.");
  const response = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      new URL(r.url()).pathname === "/api/v1/incidents",
  );
  await save(page);
  const result = await response;
  expect(result.status()).toBe(200);
  const receipt =
    (await result.json()) as Outputs["create_incident_api_v1_incidents_post"];
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Human version 1", { exact: true }),
  ).toBeVisible();
  return receipt.incident_id;
}
async function read(page: Page, path: string) {
  const response = await page.request.get(path);
  expect(response.status()).toBe(200);
  return response.json();
}
async function assertAccessible(page: Page) {
  const report = await new AxeBuilder({ page }).analyze();
  expect(
    report.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}
async function reason(page: Page, name = "Reason for this action") {
  await page
    .getByRole("dialog")
    .getByLabel(name, { exact: true })
    .fill("Human review of retained synthetic evidence.");
  await save(page);
}
async function attach(page: Page, kind: "network" | "sensor") {
  await page.getByRole("button", { name: "Attach alert", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("combobox", { name: "Alert type", exact: true })
    .selectOption(kind);
  const row = dialog
    .getByRole("row")
    .filter({ hasText: kind === "network" ? "NET-003" : "SYS-001" });
  await row.getByRole("button").click();
  await reason(page);
}

test("viewer reviews actual overview, peers, typed rule witnesses and related cases", async ({
  page,
}, info) => {
  await signIn(page, "viewer");
  const summary = await read(page, "/api/v1/dashboard/summary");
  await expect(
    page
      .locator(".overview-stat")
      .filter({ hasText: "Registered devices" })
      .locator(".metric-value"),
  ).toHaveText(summary.inventory.registered);
  await expect(
    page
      .locator(".overview-stat")
      .filter({ hasText: "Retained alerts" })
      .locator(".metric-value"),
  ).toHaveText("8");
  await expect(
    page.getByText("Synthetic lab · Capture coverage unverified", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Network events", exact: true }),
  ).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("overview.png") });
  await navigate(page, "Devices");
  await page
    .getByRole("button", { name: "Review DEV-PM-01", exact: true })
    .click();
  const peers = page.getByRole("region", {
    name: "Observed peer metadata",
    exact: true,
  });
  await expect(
    peers.getByText("[2001:db8::20]:443", { exact: true }),
  ).toBeVisible();
  await expect(
    peers.getByRole("button", { name: "Review matching metadata" }),
  ).toHaveCount(0);
  await navigate(page, "Alerts");
  await page
    .getByRole("combobox", { name: "Rule", exact: true })
    .selectOption("NET-003");
  await applyFilters(page);
  await page
    .getByRole("row")
    .filter({ hasText: "NET-003" })
    .getByRole("button")
    .click();
  await expect(
    page.getByRole("heading", {
      name: "NET-003 event-time windows",
      exact: true,
    }),
  ).toBeVisible();
  await expect(page.locator(".window-snapshot")).toHaveCount(2);
  for (const snapshot of await page.locator(".window-snapshot").all()) {
    await expect(snapshot.locator(".window-witnesses > li")).toHaveCount(5);
  }
  await expect(
    page.getByRole("button", { name: /normalized event/i }),
  ).toHaveCount(0);
  const related = page.getByRole("region", {
    name: "Related investigations",
    exact: true,
  });
  await related.locator("button.record-link").first().click();
  await expect(
    page.getByRole("heading", {
      name: "Human investigation state",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("group", {
      name: "Human investigation actions",
      exact: true,
    }),
  ).toHaveCount(0);
  expect((await page.request.get("/api/v1/events")).status()).toBe(403);
  await navigate(page, "Alerts");
  await expect(
    page.getByRole("heading", { name: "Alerts", exact: true }),
  ).toBeVisible();
});

test("admin completes a manual human investigation and preserves safe immutable history", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  const reads: Record<string, number> = {};
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (request.method() !== "GET" || !path.startsWith("/api/v1/")) return;
    const safePath = path.replace(
      /[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/g,
      ":id",
    );
    reads[safePath] = (reads[safePath] ?? 0) + 1;
  });
  const title = "Synthetic complete case " + info.project.name;
  const id = await createCase(page, title);
  const note =
    "Synthetic note <img src=x onerror=\"document.documentElement.dataset.unsafe='executed'\">";
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByLabel("Investigation note", { exact: true })
    .fill(note);
  await save(page);
  await expect(page.getByText(note, { exact: true })).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.dataset.unsafe),
  ).toBeUndefined();
  await attach(page, "network");
  await attach(page, "sensor");
  await page
    .getByRole("button", { name: "Change assignee", exact: true })
    .click();
  const chooser = page.getByRole("dialog");
  const assignee = chooser.getByRole("radio", {
    name: /Fictional Demo Analyst/,
  });
  for (let pages = 0; pages < 10; pages++) {
    await expect(chooser.getByText(/people on this page/)).toBeVisible();
    if (await assignee.count()) break;
    await chooser
      .getByRole("button", {
        name: "Next page of assignee chooser",
        exact: true,
      })
      .click();
  }
  await assignee.check();
  await reason(page);
  await page
    .getByRole("button", { name: "Mark under review", exact: true })
    .click();
  await reason(page);
  await page
    .getByRole("button", { name: "Resolve investigation", exact: true })
    .click();
  await reason(page, "Reason for resolution");
  await expect(
    page.getByRole("button", { name: "Reopen investigation", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Reopen investigation", exact: true })
    .click();
  await reason(page);
  await expect(
    page.getByText("Human version 8", { exact: true }),
  ).toBeVisible();
  const current = await read(page, `/api/v1/incidents/${id}?kind=manual`);
  expect([current.version, current.status, current.alert_count]).toEqual([
    8,
    "open",
    2,
  ]);
  const notes = await read(page, `/api/v1/incidents/${id}/notes?kind=manual`);
  expect(notes.items.map((n: { body: string }) => n.body)).toEqual([note]);
  const history = await read(
    page,
    `/api/v1/incidents/${id}/history?kind=manual`,
  );
  expect(history.items).toHaveLength(8);
  writeFileSync(
    info.outputPath("workflow-read-counts.json"),
    JSON.stringify(reads, null, 2),
  );
  await page.screenshot({ path: info.outputPath("human-investigation.png") });
});

test("post-commit response loss retries the identical original note without duplicate effects", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic response-loss case " + info.project.name,
  );
  const attempts: unknown[] = [];
  await page.route(
    `**/api/v1/incidents/${id}/notes?kind=manual`,
    async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      attempts.push(route.request().postDataJSON());
      if (attempts.length === 1) {
        const response = await route.fetch();
        expect(response.status()).toBe(200);
        await route.abort("failed");
      } else await route.continue();
    },
  );
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Investigation note", { exact: true })
    .fill("Synthetic original retry note");
  await dialog
    .getByRole("button", { name: "Save human action", exact: true })
    .click();
  await expect(
    dialog.getByRole("button", { name: "Retry original action", exact: true }),
  ).toBeVisible();
  expect(attempts).toHaveLength(1);
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toHaveLength(1);
  await expect(
    dialog.getByLabel("Investigation note", { exact: true }),
  ).toBeDisabled();
  await dialog
    .getByRole("button", { name: "Retry original action", exact: true })
    .click();
  await expect(dialog).not.toBeVisible();
  expect(attempts).toHaveLength(2);
  expect(attempts[1]).toEqual(attempts[0]);
  expect(
    (await read(page, `/api/v1/incidents/${id}?kind=manual`)).version,
  ).toBe(2);
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toHaveLength(1);
});

test("competing human versions require review and never silently resubmit a draft", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic version conflict " + info.project.name,
  );
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Investigation note", { exact: true })
    .fill("Unsubmitted competing draft");
  const session = await read(page, "/api/v1/auth/me");
  const concurrent = await page.request.post(
    `/api/v1/incidents/${id}/notes?kind=manual`,
    {
      headers: { Origin: origin, "X-CSRF-Token": session.csrf_token },
      data: {
        operation_id: crypto.randomUUID(),
        expected_version: 1,
        body: "Synthetic independent human note",
      },
    },
  );
  expect(concurrent.status()).toBe(200);
  await dialog
    .getByRole("button", { name: "Save human action", exact: true })
    .click();
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Retry original action", exact: true }),
  ).toHaveCount(0);
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(dialog).not.toBeVisible();
  await expect(
    page.getByText("Human version 2", { exact: true }),
  ).toBeVisible();
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items.map(
      (n: { body: string }) => n.body,
    ),
  ).toEqual(["Synthetic independent human note"]);
  await expect(
    page.getByText("Unsubmitted competing draft", { exact: true }),
  ).toHaveCount(0);
});

test("peer drilldown retains zero port and source filters through event detail and back", async ({
  page,
}) => {
  await signIn(page, "analyst");
  await navigate(page, "Devices");
  await page
    .getByRole("button", { name: "Review DEV-PM-01", exact: true })
    .click();
  const peers = page.getByRole("region", {
    name: "Observed peer metadata",
    exact: true,
  });
  await peers
    .getByRole("row")
    .filter({ hasText: "198.51.100.20:0" })
    .getByRole("button", { name: "Review matching metadata", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Network events", exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("Responder port", { exact: true })).toHaveValue(
    "0",
  );
  const records = page.locator("section").filter({
    has: page.getByRole("heading", {
      name: "Original normalized records",
      exact: true,
    }),
  });
  await expect(records.getByRole("row")).toHaveCount(3);
  await records.getByRole("row").nth(1).getByRole("button").click();
  await expect(
    page.getByRole("heading", {
      name: "Normalized network event",
      exact: true,
    }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Back to network events", exact: true })
    .click();
  await expect(page.getByLabel("Responder port", { exact: true })).toHaveValue(
    "0",
  );
  await page.getByLabel("Responder port", { exact: true }).fill("65535");
  await applyFilters(page);
  await expect(records.getByRole("row")).toHaveCount(2);
  await page
    .getByRole("button", { name: "Clear event filters", exact: true })
    .click();
  await expect(records.getByRole("row")).toHaveCount(12);
});

test("cross-tab sign-out clears the current investigation and unsent draft", async ({
  page,
  context,
}, info) => {
  await signIn(page, "analyst");
  const title = "Synthetic session case " + info.project.name;
  const id = await createCase(page, title);
  let writes = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname === `/api/v1/incidents/${id}/notes`
    )
      writes++;
  });
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByLabel("Investigation note", { exact: true })
    .fill("Unsent private synthetic draft");
  const other = await context.newPage();
  await other.goto("/");
  await expect(
    other.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await other.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      name: "Sign in to your workspace",
      exact: true,
    }),
  ).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText(title, { exact: true })).toHaveCount(0);
  expect(writes).toBe(0);
  expect(
    (
      await page.request.get(`/api/v1/incidents/${id}/notes?kind=manual`)
    ).status(),
  ).toBe(401);
  await other.close();
});

test("light analyst views and keyboard dialogs are accessible without viewport overflow", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  await assertAccessible(page);
  await navigate(page, "Alerts");
  await expect(
    page.getByRole("region", { name: "Alert records", exact: true }),
  ).toBeVisible();
  await assertAccessible(page);
  await navigate(page, "Incidents");
  await page
    .getByRole("button", { name: "Create manual investigation", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  const dialog: Locator = page.getByRole("dialog");
  await expect(
    dialog.getByLabel("Investigation title", { exact: true }),
  ).toBeFocused();
  await assertAccessible(page);
  await page.screenshot({ path: info.outputPath("manual-dialog.png") });
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Create manual investigation",
      exact: true,
    }),
  ).toBeFocused();
});

for (const change of ["role", "deactivate"] as const) {
  test(`current ${change} revocation clears an unsent analyst draft`, async ({
    page,
    authority,
  }, info) => {
    const username = "e2e-" + crypto.randomUUID().slice(0, 8);
    const password = crypto.randomUUID();
    const created = await authority.client.post("/api/v1/users", {
      headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
      data: {
        username,
        password,
        display_name: "Fictional authority boundary analyst",
        role: "analyst",
      },
    });
    expect(created.status()).toBe(201);
    const person = await created.json();
    await signIn(page, "analyst", username, password);
    const title = `Synthetic current authority ${change} ${info.project.name}`;
    await createCase(page, title);
    await page.getByRole("button", { name: "Add note", exact: true }).click();
    await page
      .getByRole("dialog")
      .getByLabel("Investigation note", { exact: true })
      .fill("Unsent authority-bound synthetic draft");
    const changed = await authority.client.patch(`/api/v1/users/${person.id}`, {
      headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
      data: {
        version: 1,
        ...(change === "role" ? { role: "viewer" } : { active: false }),
      },
    });
    expect(changed.status()).toBe(200);
    // Visibility revalidation is a real session check; the modal keeps background controls inert.
    await page.evaluate(() =>
      document.dispatchEvent(new Event("visibilitychange")),
    );
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByText(title, { exact: true })).toHaveCount(0);
    if (change === "role") {
      await signIn(page, "viewer", username, password);
      await expect(
        page
          .getByRole("navigation", { name: "Main navigation" })
          .getByRole("button", { name: "Network events", exact: true }),
      ).toHaveCount(0);
      await navigate(page, "Incidents");
      await expect(
        page.getByRole("button", {
          name: "Create manual investigation",
          exact: true,
        }),
      ).toHaveCount(0);
    }
  });
}

test("a failed alert refresh hides cached records and recovers only through explicit retry", async ({
  page,
}) => {
  await signIn(page, "viewer");
  await navigate(page, "Alerts");
  const records = page.getByRole("region", {
    name: "Alert records",
    exact: true,
  });
  await expect(records).toBeVisible();
  const oldTitle = (await read(page, "/api/v1/alerts")).items[0].title;
  let fail = true;
  await page.route("**/api/v1/alerts?*", async (route) => {
    if (fail)
      await route.fulfill({
        status: 503,
        contentType: "text/html",
        body: "<script>untrusted failure body</script>",
      });
    else await route.continue();
  });
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(
    page.getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(records).toHaveCount(0);
  await expect(page.getByText(oldTitle, { exact: true })).toHaveCount(0);
  await expect(
    page.getByText("untrusted failure body", { exact: false }),
  ).toHaveCount(0);
  fail = false;
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(records).toBeVisible();
});

test("a late real alert response cannot restore records after sign-out", async ({
  page,
}) => {
  await signIn(page, "viewer");
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let captured!: () => void;
  const ready = new Promise<void>((resolve) => {
    captured = resolve;
  });
  let delivered!: () => void;
  const delivery = new Promise<void>((resolve) => {
    delivered = resolve;
  });
  await page.route("**/api/v1/alerts?*", async (route) => {
    if (new URL(route.request().url()).searchParams.get("limit") !== "20")
      return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    captured();
    await held;
    try {
      await route.fulfill({ response });
    } catch {
      /* Revoked epoch may abort this request. */
    } finally {
      delivered();
    }
  });
  try {
    await navigate(page, "Alerts");
    await ready;
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
  } finally {
    release();
  }
  await delivery;
  await expect(
    page.getByRole("region", { name: "Alert records", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", {
      name: "Sign in to your workspace",
      exact: true,
    }),
  ).toBeVisible();
});
