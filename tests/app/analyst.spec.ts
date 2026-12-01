import { type Locator } from "@playwright/test";
import {
  openSignIn,
  expect,
  test,
  actorFor,
  captureJson,
  type Page,
} from "./fixture";
import { readFileSync, writeFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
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
  await openSignIn(page);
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
  const result = await captureJson(
    page,
    "POST",
    (url) => url.pathname === "/api/v1/incidents",
    () => save(page),
  );
  expect(result.status).toBe(200);
  const receipt =
    result.body as Outputs["create_incident_api_v1_incidents_post"];
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Human version 1", { exact: true }),
  ).toBeVisible();
  return receipt.incident_id;
}
async function read(page: Page, path: string) {
  let response = await page.request.get(path);
  if (response.status() === 429) {
    // The shared read budget is per minute. Only this idempotent read waits out the window
    // (never a write), so long journeys stay inside the unchanged production limit.
    const wait = Number(response.headers()["retry-after"]);
    expect(wait).toBeGreaterThan(0);
    expect(wait).toBeLessThanOrEqual(60);
    await new Promise((resolve) => setTimeout(resolve, wait * 1000 + 100));
    response = await page.request.get(path);
  }
  expect(response.status()).toBe(200);
  return response.json();
}
async function reviewListedCase(
  page: Page,
  kind: string,
  id: string,
  title: string,
) {
  const detail = await captureJson(
    page,
    "GET",
    (url) =>
      url.pathname === `/api/v1/incidents/${id}` &&
      url.searchParams.get("kind") === kind,
    () =>
      page
        .getByRole("button", {
          name: "Review investigation: " + title,
          exact: true,
        })
        .first()
        .click(),
  );
  expect(detail.status).toBe(200);
  const record =
    detail.body as Outputs["incident_detail_api_v1_incidents__incident_id__get"];
  expect([record.id, record.kind]).toEqual([id, kind]);
}
async function assertAccessible(page: Page) {
  // Entrance motion is finite; measure contrast on the settled page.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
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

test("local assistance requires edited source review and explicit human note save", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic assistance review " + info.project.name,
  );
  const writes: unknown[] = [];
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname === `/api/v1/incidents/${id}/notes`
    )
      writes.push(request.postDataJSON());
  });
  const panel = page.getByRole("region", {
    name: "Investigation assistance",
    exact: true,
  });
  await panel
    .getByRole("button", {
      name: "Prepare investigation draft",
      exact: true,
    })
    .click();
  await expect(
    panel.getByRole("heading", {
      name: "Prepared investigation explanation",
      exact: true,
    }),
  ).toBeFocused();
  await expect(
    panel.getByText("Local deterministic explanation", { exact: true }),
  ).toBeVisible();
  await expect(
    panel.getByText(
      "External AI is disabled. This explanation was prepared locally.",
      {
        exact: true,
      },
    ),
  ).toBeVisible();
  const summary = await panel
    .getByRole("region", { name: "Prepared explanation text", exact: true })
    .textContent();
  expect(summary).toBeTruthy();
  const draft = "Draft for human review and editing.\n" + summary;
  expect(writes).toEqual([]);
  expect(
    (await read(page, `/api/v1/incidents/${id}?kind=manual`)).version,
  ).toBe(1);
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toEqual([]);
  await assertAccessible(page);
  await panel
    .getByRole("button", { name: "Review and edit as note", exact: true })
    .evaluate((element) => element.closest("section")?.scrollIntoView());
  await page.screenshot({ path: info.outputPath("assistance-prepared.png") });
  await panel
    .getByRole("button", { name: "Review and edit as note", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Note format", { exact: true })).toHaveValue(
    "plain_text",
  );
  await expect(
    dialog.getByLabel("Investigation note", { exact: true }),
  ).toHaveValue(draft);
  const edited = "Human reviewed synthetic case.\n" + draft;
  await dialog.getByLabel("Investigation note", { exact: true }).fill(edited);
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", { name: "Review your note", exact: true }),
  ).toBeFocused();
  await expect(dialog.locator(".note-source")).toHaveText(edited);
  expect(
    await dialog
      .getByRole("region", { name: "Note preview", exact: true })
      .locator(".note-body")
      .innerText(),
  ).toBe(edited);
  expect(writes).toEqual([]);
  await assertAccessible(page);
  await page.screenshot({
    path: info.outputPath("assistance-source-review.png"),
  });
  await dialog
    .getByRole("button", { name: "Save reviewed note", exact: true })
    .click();
  await expect(dialog).not.toBeVisible();
  await expect(
    page.getByText("Human version 2", { exact: true }),
  ).toBeVisible();
  expect(writes).toHaveLength(1);
  const notes = await read(page, `/api/v1/incidents/${id}/notes?kind=manual`);
  expect(notes.items[0].body).toBe(edited);
  expect(notes.items[0].body_format).toBe("plain_text");
  const current = await read(page, `/api/v1/incidents/${id}?kind=manual`);
  expect(current.status).toBe("open");
  expect(current.version).toBe(2);
});

test("cited sources retain the same prepared draft during evidence review", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  await createCase(page, "Synthetic cited assistance " + info.project.name);
  await attach(page, "network");
  const panel = page.getByRole("region", {
    name: "Investigation assistance",
    exact: true,
  });
  let preparations = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname.endsWith("/assistance")
    )
      preparations++;
  });
  await panel
    .getByRole("button", { name: "Prepare investigation draft", exact: true })
    .click();
  await expect(
    panel.getByRole("button", { name: "Review and edit as note", exact: true }),
  ).toBeVisible();
  const source = await panel
    .getByRole("region", { name: "Prepared explanation text" })
    .innerText();
  await panel.locator(".assistance-structure > summary").click();
  for (const summary of await panel
    .locator(".assistance-citations > summary")
    .all())
    await summary.click();
  await panel
    .getByRole("button", { name: "Open network alert evidence", exact: true })
    .first()
    .click();
  await expect(panel).toBeVisible();
  await page
    .getByRole("button", { name: "Back to prepared draft", exact: true })
    .click();
  await expect(
    panel.getByRole("region", { name: "Prepared explanation text" }),
  ).toHaveText(source);
  expect(preparations).toBe(1);
  await panel
    .getByRole("button", { name: "Review and edit as note", exact: true })
    .click();
  await expect(
    page.getByRole("dialog").getByLabel("Investigation note", { exact: true }),
  ).not.toBeEmpty();
});

test("stale assistance offers explicit current investigation refresh", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic stale assistance " + info.project.name,
  );
  let stale = true;
  let preparations = 0;
  await page.route(`**/api/v1/incidents/${id}/assistance?*`, async (route) => {
    preparations++;
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const data = await response.json();
    if (stale) data.bundle.minimized_evidence.case.version++;
    await route.fulfill({ response, json: data });
  });
  const panel = page.getByRole("region", {
    name: "Investigation assistance",
    exact: true,
  });
  await panel
    .getByRole("button", { name: "Prepare investigation draft", exact: true })
    .click();
  await panel
    .getByRole("button", { name: "Refresh investigation", exact: true })
    .click();
  expect(preparations).toBe(1);
  stale = false;
  await panel
    .getByRole("button", { name: "Prepare investigation draft", exact: true })
    .click();
  await expect(
    panel.getByRole("button", { name: "Review and edit as note", exact: true }),
  ).toBeVisible();
  expect(preparations).toBe(2);
});

test("long assistance drafts are preserved and require human editing before review", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic long assistance " + info.project.name,
  );
  const long = "x".repeat(4001);
  await page.route(`**/api/v1/incidents/${id}/assistance?*`, async (route) => {
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const data = await response.json();
    data.analysis.draft = long;
    await route.fulfill({ response, json: data });
  });
  const panel = page.getByRole("region", {
    name: "Investigation assistance",
    exact: true,
  });
  await panel
    .getByRole("button", { name: "Prepare investigation draft", exact: true })
    .click();
  await panel
    .getByRole("button", { name: "Review and edit as note", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  const source = dialog.getByLabel("Investigation note", { exact: true });
  await expect(source).toHaveValue(long);
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await expect(source).toBeFocused();
  await expect(
    dialog.getByRole("heading", { name: "Review your note", exact: true }),
  ).toHaveCount(0);
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toEqual([]);
  await source.fill("Human review of the selected synthetic evidence.");
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await expect(dialog.locator(".note-source")).toHaveText(
    "Human review of the selected synthetic evidence.",
  );
  await assertAccessible(page);
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(dialog).not.toBeVisible();
  expect(
    (await read(page, `/api/v1/incidents/${id}?kind=manual`)).version,
  ).toBe(1);
});

test("cancelled assistance ignores a late real response and saves no note", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic cancelled assistance " + info.project.name,
  );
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
  await page.route(`**/api/v1/incidents/${id}/assistance?*`, async (route) => {
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    captured();
    await held;
    try {
      await route.fulfill({ response });
    } catch {
      /* Explicit cancellation may discard this interception. */
    } finally {
      delivered();
    }
  });
  const panel = page.getByRole("region", {
    name: "Investigation assistance",
    exact: true,
  });
  try {
    await panel
      .getByRole("button", { name: "Prepare investigation draft", exact: true })
      .click();
    await ready;
    await panel
      .getByRole("button", { name: "Cancel preparation", exact: true })
      .click();
  } finally {
    release();
  }
  await delivery;
  await expect(
    panel.getByRole("button", {
      name: "Prepare investigation draft",
      exact: true,
    }),
  ).toBeFocused();
  await expect(
    panel.getByRole("button", { name: "Review and edit as note", exact: true }),
  ).toHaveCount(0);
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toEqual([]);
  expect(
    (await read(page, `/api/v1/incidents/${id}?kind=manual`)).version,
  ).toBe(1);
});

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
  ).toHaveText(String(summary.alerts.total));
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
  // A late read may wait out the one-minute read window (see read()).
  test.setTimeout(120_000);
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
  // The investigation timeline repeats notes; check the notes panel itself.
  const notesPanel = page.getByRole("region", { name: "Investigation notes" });
  await expect(notesPanel.getByText(note, { exact: true })).toBeVisible();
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
  await expect(chooser.getByText(/people on this page/)).toBeVisible();
  let assigneePages = 1;
  while (!(await assignee.count())) {
    const next = chooser.getByRole("button", {
      name: "Next page of assignee chooser",
      exact: true,
    });
    await expect(next).toBeEnabled();
    const result = await captureJson(
      page,
      "GET",
      (url) => url.pathname === "/api/v1/investigation-assignees",
      () => next.click(),
    );
    expect(result.status).toBe(200);
    const people =
      result.body as Outputs["investigation_assignees_api_v1_investigation_assignees_get"];
    expect(people.items.length).toBeGreaterThan(0);
    await expect(
      chooser.locator(
        'input[name="assignee"][value="' + people.items[0].id + '"]',
      ),
    ).toBeVisible();
    assigneePages++;
  }
  console.log("assignee_pages_reviewed:", assigneePages);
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
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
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

for (const draftFormat of ["plain_text", "markdown"] as const) {
  for (const change of ["role", "deactivate"] as const) {
    test(`current ${change} revocation clears an unsent ${draftFormat} analyst draft`, async ({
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
      if (draftFormat === "markdown") {
        await page
          .getByRole("dialog")
          .getByLabel("Note format", { exact: true })
          .selectOption("markdown");
        await page
          .getByRole("dialog")
          .getByRole("button", { name: "Review note", exact: true })
          .click();
        await expect(
          page.getByRole("heading", { name: "Review your note", exact: true }),
        ).toBeVisible();
      }
      const changed = await authority.client.patch(
        `/api/v1/users/${person.id}`,
        {
          headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
          data: {
            version: 1,
            ...(change === "role" ? { role: "viewer" } : { active: false }),
          },
        },
      );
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
      // Editor dialogs only: the sign-in dialog may open once the session ends.
      await expect(
        page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
      ).toHaveCount(0);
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

test("formatted notes require human source review and persist safe presentation", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic formatted note " + info.project.name,
  );
  const plainSource =
    "Literal **plain** [reference](https://example.invalid/plain) <img src=ignored>";
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByLabel("Investigation note", { exact: true })
    .fill(plainSource);
  await save(page);
  await expect(
    page
      .getByRole("region", { name: "Investigation notes" })
      .locator(".note-body")
      .filter({ hasText: plainSource }),
  ).toBeVisible();
  const writes: unknown[] = [];
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname === `/api/v1/incidents/${id}/notes`
    )
      writes.push(request.postDataJSON());
  });
  const source =
    "## Synthetic evidence\n\n**Observed** metadata and *human review*.\n\n- `Fictional peer`\n- [Reference](https://example.invalid/forbidden)\n\n> Review the original signal.\n\n![omitted](https://example.invalid/forbidden-image)\n\n<script>document.documentElement.dataset.unsafe='executed'</script>";
  const external: string[] = [];
  await page.route("https://example.invalid/**", async (route) => {
    external.push(route.request().url());
    await route.abort();
  });
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Note format", { exact: true })).toHaveValue(
    "plain_text",
  );
  await dialog
    .getByLabel("Note format", { exact: true })
    .selectOption("markdown");
  await dialog.getByLabel("Investigation note", { exact: true }).fill(source);
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", { name: "Review your note", exact: true }),
  ).toBeFocused();
  await expect(dialog.locator(".note-source")).toHaveText(source);
  const preview = dialog
    .getByRole("region", {
      name: "Note preview",
      exact: true,
    })
    .locator(".formatted-note");
  await expect(
    preview.locator("strong").filter({ hasText: "Observed" }),
  ).toBeVisible();
  await expect(preview.locator("em")).toHaveText("human review");
  await expect(preview.locator("blockquote")).toContainText(
    "Review the original signal.",
  );
  await expect(
    preview.locator("a, img, script, iframe, object, video, audio, svg"),
  ).toHaveCount(0);
  expect(writes).toHaveLength(0);
  await assertAccessible(page);
  await dialog.getByRole("button", { name: "Edit draft", exact: true }).click();
  await expect(
    dialog.getByLabel("Investigation note", { exact: true }),
  ).toBeFocused();
  await expect(
    dialog.getByLabel("Investigation note", { exact: true }),
  ).toHaveValue(source);
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await page.screenshot({ path: info.outputPath("formatted-note-review.png") });
  await dialog
    .getByRole("button", { name: "Save reviewed note", exact: true })
    .click();
  await expect(dialog).not.toBeVisible();
  const recorded = page.getByRole("region", {
    name: "Investigation notes",
    exact: true,
  });
  await expect(
    recorded.locator(".formatted-note strong").filter({ hasText: "Observed" }),
  ).toBeVisible();
  await expect(
    recorded.locator(
      ".formatted-note a, .formatted-note img, .formatted-note script",
    ),
  ).toHaveCount(0);
  await recorded.getByText("Original Markdown source", { exact: true }).click();
  await expect(recorded.locator(".note-source")).toHaveText(source);
  expect(writes).toHaveLength(1);
  const notes = await read(page, `/api/v1/incidents/${id}/notes?kind=manual`);
  expect(notes.items).toHaveLength(2);
  expect([notes.items[0].body, notes.items[0].body_format]).toEqual([
    source,
    "markdown",
  ]);
  expect([notes.items[1].body, notes.items[1].body_format]).toEqual([
    plainSource,
    "plain_text",
  ]);
  await expect(recorded.locator(".note-body")).toHaveText(plainSource);
  expect(external).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.dataset.unsafe),
  ).toBeUndefined();
  await assertAccessible(page);
  await page.screenshot({
    path: info.outputPath("formatted-note-recorded.png"),
  });
});

for (const role of ["admin", "analyst"] as const) {
  for (const kind of ["manual", "network", "sensor"] as const) {
    test(`formatted note ${role} ${kind} persists across reload for viewer review`, async ({
      page,
    }, info) => {
      await signIn(page, role);
      let id: string, title: string;
      if (kind === "manual") {
        title = `Synthetic formatted ${role} ${info.project.name}`;
        id = await createCase(page, title);
      } else {
        const items = (
          await read(page, `/api/v1/incidents?kind=${kind}&limit=1`)
        ).items;
        expect(items).toHaveLength(1);
        ({ id, title } = items[0]);
        await navigate(page, "Incidents");
        await page
          .getByRole("combobox", { name: "Record type", exact: true })
          .selectOption(kind);
        await applyFilters(page);
        await reviewListedCase(page, kind, id, title);
      }
      const label = `Fictional ${kind} metadata - ${role} ${info.project.name} repeat ${info.repeatEachIndex}`;
      const source = `### ${role} review\n\n**${label}**\n\n1. Observe the original evidence.\n2. Record a human decision.`;
      await page.getByRole("button", { name: "Add note", exact: true }).click();
      const dialog = page.getByRole("dialog");
      await dialog
        .getByLabel("Note format", { exact: true })
        .selectOption("markdown");
      await dialog
        .getByLabel("Investigation note", { exact: true })
        .fill(source);
      await dialog
        .getByRole("button", { name: "Review note", exact: true })
        .click();
      await dialog
        .getByRole("button", { name: "Save reviewed note", exact: true })
        .click();
      await expect(dialog).not.toBeVisible();
      const notes = await read(
        page,
        `/api/v1/incidents/${id}/notes?kind=${kind}`,
      );
      const note = notes.items.find(
        (value: { body: string }) => value.body === source,
      );
      expect(note.body_format).toBe("markdown");
      await page.getByRole("button", { name: "Sign out", exact: true }).click();
      await expect(
        page.getByRole("heading", {
          name: "Sign in to your workspace",
          exact: true,
        }),
      ).toBeVisible();
      await signIn(page, "viewer");
      await page.reload();
      await expect(
        page.getByRole("heading", { name: "Overview", exact: true }),
      ).toBeVisible();
      await navigate(page, "Incidents");
      await page
        .getByRole("combobox", { name: "Record type", exact: true })
        .selectOption(kind);
      await applyFilters(page);
      await reviewListedCase(page, kind, id, title);
      const recorded = page.getByRole("region", {
        name: "Investigation notes",
        exact: true,
      });
      await expect(
        recorded.locator(".formatted-note strong").filter({
          hasText: label,
        }),
      ).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Add note", exact: true }),
      ).toHaveCount(0);
      await expect(recorded.locator(".formatted-note ol")).not.toHaveCount(0);
    });
  }
}

test("formatted note response loss preserves original reviewed source and format on retry", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic formatted retry " + info.project.name,
  );
  const attempts: unknown[] = [];
  await page.route(
    `**/api/v1/incidents/${id}/notes?kind=manual`,
    async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      attempts.push(route.request().postDataJSON());
      if (attempts.length === 1) {
        const response = await route.fetch({ maxRetries: 0 });
        expect(response.status()).toBe(200);
        await route.abort("failed");
      } else await route.continue();
    },
  );
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const source = "## Frozen human review\n\n**Original** fictional annotation.";
  await dialog
    .getByLabel("Note format", { exact: true })
    .selectOption("markdown");
  await dialog.getByLabel("Investigation note", { exact: true }).fill(source);
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await dialog
    .getByRole("button", { name: "Save reviewed note", exact: true })
    .click();
  await expect(
    dialog.getByRole("button", { name: "Retry original action", exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Edit draft", exact: true }),
  ).toHaveCount(0);
  await expect(
    dialog.getByLabel("Note format", { exact: true }),
  ).toBeDisabled();
  await expect(
    dialog.getByLabel("Investigation note", { exact: true }),
  ).toBeDisabled();
  await expect(dialog.locator(".note-source")).toHaveText(source);
  expect(attempts).toHaveLength(1);
  await dialog
    .getByLabel("Investigation note", { exact: true })
    .evaluate((field: HTMLTextAreaElement) => {
      field.value = "Unreviewed replacement";
    });
  await dialog
    .getByRole("button", { name: "Retry original action", exact: true })
    .click();
  await expect(dialog).not.toBeVisible();
  expect(attempts).toHaveLength(2);
  expect(attempts[1]).toEqual(attempts[0]);
  const notes = await read(page, `/api/v1/incidents/${id}/notes?kind=manual`);
  expect(notes.items).toHaveLength(1);
  expect([notes.items[0].body, notes.items[0].body_format]).toEqual([
    source,
    "markdown",
  ]);
  expect(
    (await read(page, `/api/v1/incidents/${id}?kind=manual`)).version,
  ).toBe(2);
});

test("formatted note bounds and keyboard source review preserve the full Unicode allowance", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic Unicode review " + info.project.name,
  );
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Note format", { exact: true })
    .selectOption("markdown");
  const body = dialog.getByLabel("Investigation note", { exact: true });
  await body.fill("😀".repeat(4001));
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await expect(dialog.getByRole("alert")).toContainText("4000 characters");
  await expect(body).toBeFocused();
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toHaveLength(0);
  const source = "😀".repeat(4000);
  await body.fill(source);
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  await expect(
    dialog.getByRole("heading", { name: "Review your note", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog.locator(".note-source")).toBeFocused();
  await page.keyboard.press("PageDown");
  await expect
    .poll(() =>
      dialog.locator(".note-source").evaluate((element) => element.scrollTop),
    )
    .toBeGreaterThan(0);
  await assertAccessible(page);
  await dialog
    .getByRole("button", { name: "Save reviewed note", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  await expect(dialog).not.toBeVisible();
  const notes = await read(page, `/api/v1/incidents/${id}/notes?kind=manual`);
  expect(notes.items).toHaveLength(1);
  expect([notes.items[0].body, notes.items[0].body_format]).toEqual([
    source,
    "markdown",
  ]);
  await assertAccessible(page);
});

for (const bodyFormat of ["plain_text", "markdown"] as const) {
  test(`canonical whitespace ${bodyFormat} keeps review count and stored source identical`, async ({
    page,
  }, info) => {
    await signIn(page, "analyst");
    const id = await createCase(
      page,
      `Synthetic canonical ${bodyFormat} ${info.project.name}`,
    );
    const writes: unknown[] = [];
    page.on("request", (request) => {
      if (
        request.method() === "POST" &&
        new URL(request.url()).pathname === `/api/v1/incidents/${id}/notes`
      )
        writes.push(request.postDataJSON());
    });
    const full = "\uFEFF" + "a".repeat(3998) + "\uFEFF";
    const samples = [
      { input: "\u0085\u2003**Cafe\u0301**\u0085", expected: "**Café**" },
      {
        input: "\uFEFF**Fictional**\uFEFF",
        expected: "\uFEFF**Fictional**\uFEFF",
      },
      { input: full, expected: full },
    ];
    for (const sample of samples) {
      await page.getByRole("button", { name: "Add note", exact: true }).click();
      const dialog = page.getByRole("dialog");
      await dialog
        .getByLabel("Note format", { exact: true })
        .selectOption(bodyFormat);
      await dialog
        .getByLabel("Investigation note", { exact: true })
        .fill(sample.input);
      await expect(
        dialog.getByText(
          `${[...sample.expected].length} / 4000 normalized characters`,
          { exact: true },
        ),
      ).toBeVisible();
      if (bodyFormat === "markdown") {
        await dialog
          .getByRole("button", { name: "Review note", exact: true })
          .click();
        expect(await dialog.locator(".note-source").textContent()).toBe(
          sample.expected,
        );
        await dialog
          .getByRole("button", { name: "Save reviewed note", exact: true })
          .click();
        await expect(dialog).not.toBeVisible();
      } else await save(page);
      const notes = await read(
        page,
        `/api/v1/incidents/${id}/notes?kind=manual`,
      );
      expect([notes.items[0].body, notes.items[0].body_format]).toEqual([
        sample.expected,
        bodyFormat,
      ]);
    }
    expect(writes).toHaveLength(3);
    for (const sample of [
      { input: "\u0085", length: 0 },
      { input: "\uFEFF" + "a".repeat(3999) + "\uFEFF", length: 4001 },
    ]) {
      await page.getByRole("button", { name: "Add note", exact: true }).click();
      const dialog = page.getByRole("dialog");
      await dialog
        .getByLabel("Note format", { exact: true })
        .selectOption(bodyFormat);
      const field = dialog.getByLabel("Investigation note", { exact: true });
      await field.fill(sample.input);
      await expect(
        dialog.getByText(`${sample.length} / 4000 normalized characters`, {
          exact: true,
        }),
      ).toBeVisible();
      await dialog
        .getByRole("button", {
          name: bodyFormat === "markdown" ? "Review note" : "Save human action",
          exact: true,
        })
        .click();
      await expect(dialog.getByRole("alert")).toContainText("4000 characters");
      await expect(field).toBeFocused();
      expect(writes).toHaveLength(3);
      await assertAccessible(page);
      await page.keyboard.press("Escape");
      await expect(dialog).not.toBeVisible();
    }
    expect(
      (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
    ).toHaveLength(3);
  });
}

test("bounded oversized Markdown draft stays local without changing its source", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic oversized draft " + info.project.name,
  );
  let writes = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname === `/api/v1/incidents/${id}/notes`
    )
      writes++;
  });
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Note format", { exact: true })
    .selectOption("markdown");
  const field = dialog.getByLabel("Investigation note", { exact: true });
  const source = "a" + " ".repeat(60000) + "b";
  const start = performance.now();
  await field.fill(source);
  const fillMilliseconds = Math.round(performance.now() - start);
  console.log("bounded_editor_fill_ms:", fillMilliseconds);
  await info.attach("bounded-editor-latency", {
    body: JSON.stringify({ rawScalars: source.length, fillMilliseconds }),
    contentType: "application/json",
  });
  await expect(
    dialog.getByText("60002 / 4000 normalized characters", { exact: true }),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Review note", exact: true })
    .click();
  await expect(dialog.getByRole("alert")).toContainText("4000 characters");
  await expect(field).toBeFocused();
  await expect(field).toHaveValue(source);
  expect(writes).toBe(0);
  expect(
    (await read(page, `/api/v1/incidents/${id}/notes?kind=manual`)).items,
  ).toHaveLength(0);
});

test("an AI-assisted summary is offered with a notice and a button, never swapped in", async ({
  page,
}, info) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page, "analyst");
  const id = await createCase(
    page,
    "Synthetic async assistance " + info.project.name,
  );
  let polls = 0;
  await page.route(`**/api/v1/incidents/${id}/assistance?*`, async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    if (route.request().method() === "POST") {
      data.generation = { state: "pending", reason: null, ai_analysis: null };
    } else {
      polls++;
      data.generation = {
        state: "succeeded",
        reason: null,
        ai_analysis: {
          ...data.analysis,
          mode: "ai_assisted",
          reason: null,
          model_version: "synthetic-model-1",
          summary:
            "AI-generated investigative assistance - verify against source evidence.\n" +
            data.analysis.summary,
        },
      };
    }
    await route.fulfill({ response, json: data });
  });
  const panel = page.getByRole("region", {
    name: "Investigation assistance",
    exact: true,
  });
  await panel
    .getByRole("button", { name: "Prepare investigation draft", exact: true })
    .click();
  await expect(panel.getByText("AI summary generating…")).toBeVisible();
  const summary = panel.getByRole("region", {
    name: "Prepared explanation text",
  });
  const before = await summary.innerText();
  await expect(panel.getByText("AI-assisted summary available")).toBeVisible({
    timeout: 20_000,
  });
  expect(polls).toBeGreaterThan(0);
  // The notice never moves focus or changes the text the analyst is reading.
  expect(await summary.innerText()).toBe(before);
  expect(
    await panel.evaluate((element) => element.contains(document.activeElement)),
  ).toBe(true);
  expect(
    await panel.evaluate(() => document.activeElement?.tagName === "BUTTON"),
  ).toBe(false);
  await expect(panel.locator("[class*='spin'], [class*='pulse']")).toHaveCount(
    0,
  );
  await panel
    .getByRole("button", { name: "Show AI summary", exact: true })
    .click();
  await expect(summary).toContainText("AI-generated investigative assistance");
  const report = await new AxeBuilder({ page }).include("main").analyze();
  expect(report.violations).toEqual([]);
  await panel
    .getByRole("button", {
      name: "Show deterministic explanation",
      exact: true,
    })
    .click();
  expect(await summary.innerText()).toBe(before);
});
