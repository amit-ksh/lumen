import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { openSignIn, test, expect, actorFor, type Page } from "./fixture";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";
type DeviceRead = Outputs["device_detail_api_v1_devices__device_id__get"];
type Device = Outputs["create_device_api_v1_devices_post"];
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
async function read(page: Page, path: string) {
  const result = await page.request.get(path);
  expect(result.status()).toBe(200);
  return result.json();
}
async function scope(page: Page, device: Device) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Baselines", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Baselines", exact: true }),
  ).toBeVisible();
  const select = page.getByRole("combobox", {
    name: "Device for baseline review",
    exact: true,
  });
  for (let pages = 0; pages < 12; pages++) {
    await expect(select).toBeVisible();
    if (await select.locator(`option[value="${device.id}"]`).count()) break;
    await page
      .getByRole("button", {
        name: "Next page of baseline inventory",
        exact: true,
      })
      .click();
  }
  await select.selectOption(device.id);
  const segments = await read(page, "/api/v1/capture-segments?limit=100");
  const mappings = await read(
    page,
    `/api/v1/device-mappings?device_id=${device.id}&limit=100`,
  );
  const segment = (mappings.items[0]?.capture_segment_id ??
    segments.items[0].id) as string;
  const chooser = page.getByRole("combobox", {
    name: "Capture segment",
    exact: true,
  });
  const optionValues = () =>
    chooser
      .locator("option")
      .evaluateAll((options) =>
        options.map((option) => option.getAttribute("value")),
      );
  for (let pages = 0; pages < 12; pages++) {
    await expect(chooser).toBeVisible();
    await expect(chooser).toBeEnabled();
    if (await chooser.locator(`option[value="${segment}"]`).count()) break;
    const before = await optionValues();
    await page
      .getByRole("navigation", {
        name: "Baseline capture choices",
        exact: true,
      })
      .getByRole("button", { name: "Next page", exact: true })
      .click();
    await expect
      .poll(
        async () =>
          (await chooser.isEnabled()) &&
          JSON.stringify(await optionValues()) !== JSON.stringify(before),
      )
      .toBe(true);
  }
  await chooser.selectOption(segment);
  await expect(
    page.getByText("Status at last successful check", { exact: true }),
  ).toBeVisible();
  return segment;
}
function policyPath(device: string, segment: string, revisions = false) {
  return `/api/v1/devices/${device}/baseline${revisions ? "/revisions" : ""}?capture_segment_id=${segment}`;
}

test("capture choices stay unavailable until each actual page response arrives", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  const identity = await read(page, "/api/v1/auth/me");
  const existing = await read(page, "/api/v1/capture-segments?limit=100");
  for (let n = existing.items.length; n < 21; n++) {
    const created = await page.request.post("/api/v1/capture-segments", {
      headers: { Origin: origin, "X-CSRF-Token": identity.csrf_token },
      data: {
        slug: "loading-" + crypto.randomUUID(),
        name: "Fictional delayed capture choice " + n,
        capture_scope: "Synthetic choice pagination only; no live coverage.",
      },
    });
    expect(created.status()).toBe(201);
  }
  const first = await read(page, "/api/v1/capture-segments?limit=20");
  expect(first.next_cursor).toBeTruthy();
  const second = await read(
    page,
    "/api/v1/capture-segments?limit=20&after=" +
      encodeURIComponent(first.next_cursor),
  );
  expect(second.items.length).toBeGreaterThan(0);
  let releaseFirst!: () => void, releaseNext!: () => void;
  const firstGate = new Promise<void>((resolve) => (releaseFirst = resolve));
  const nextGate = new Promise<void>((resolve) => (releaseNext = resolve));
  const matches = (url: string, next: boolean) => {
    const value = new URL(url);
    return (
      value.pathname === "/api/v1/capture-segments" &&
      value.searchParams.get("limit") === "20" &&
      value.searchParams.has("after") === next
    );
  };
  const pattern = "**/api/v1/capture-segments?*";
  await page.route(pattern, async (route) => {
    const response = await route.fetch();
    await (matches(route.request().url(), true) ? nextGate : firstGate);
    await route.fulfill({ response });
  });
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Baselines", exact: true })
    .click();
  const inventory = page.getByRole("combobox", {
    name: "Device for baseline review",
    exact: true,
  });
  await expect(inventory.locator("option").nth(1)).toBeAttached();
  const firstRequest = page.waitForRequest((r) => matches(r.url(), false));
  const firstResponse = page.waitForResponse((r) => matches(r.url(), false));
  let nextResponse: ReturnType<Page["waitForResponse"]> | undefined;
  const chooser = page.getByRole("combobox", {
    name: "Capture segment",
    exact: true,
  });
  try {
    await inventory.selectOption({ index: 1 });
    await firstRequest;
    await expect(chooser).toBeDisabled();
    await expect(
      page
        .getByRole("status", { name: "" })
        .filter({ hasText: "Loading capture segments" }),
    ).toBeVisible();
    releaseFirst();
    await firstResponse;
    await expect(chooser).toBeEnabled();
    await chooser.selectOption(first.items[0].id);
    const nextRequest = page.waitForRequest((r) => matches(r.url(), true));
    nextResponse = page.waitForResponse((r) => matches(r.url(), true));
    await page
      .getByRole("navigation", {
        name: "Baseline capture choices",
        exact: true,
      })
      .getByRole("button", { name: "Next page", exact: true })
      .click();
    await nextRequest;
    await expect(chooser).toBeDisabled();
    await expect(chooser).toHaveValue(first.items[0].id);
    await page.screenshot({
      path: `artifacts/checkpoint79-capture-loading-${info.project.name}.png`,
    });
    releaseNext();
    await nextResponse;
    await expect(chooser).toBeEnabled();
    await chooser.selectOption(second.items[0].id);
    await expect(
      page.getByText("Status at last successful check", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: `artifacts/checkpoint79-capture-loaded-${info.project.name}.png`,
    });
  } finally {
    releaseFirst();
    releaseNext();
    await firstResponse;
    await nextResponse;
    await page.unroute(pattern);
  }
});
async function openDraft(page: Page) {
  await page
    .getByRole("button", { name: "Draft baseline approval", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("combobox", { name: "Publication state", exact: true }),
  ).toBeVisible();
  return dialog;
}
async function review(page: Page) {
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Approval rationale", { exact: true })
    .fill("Human review of fictional scoped lab policy.");
  await dialog
    .getByRole("button", { name: "Review publication", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", {
      name: "Review the complete publication",
      exact: true,
    }),
  ).toBeFocused();
  await dialog.getByRole("checkbox").check();
}
async function approve(page: Page) {
  const response = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      /\/baseline\/revisions\?/.test(r.url()),
  );
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve publication", exact: true })
    .click();
  const result = await response;
  expect(result.status()).toBe(201);
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await expect(
    page.getByText("Status at last successful check", { exact: true }),
  ).toBeVisible();
  return (await result.json()) as Outputs["publish_api_v1_devices__device_id__baseline_revisions_post"];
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

test("baseline approvals publish, retire and reactivate explicit empty policy with immutable history", async ({
  page,
  authority,
}, info) => {
  const created = await authority.client.post("/api/v1/devices", {
    headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
    data: {
      asset_tag: "POLICY-" + info.project.name.toUpperCase(),
      name: "Fictional approval lab",
      profile: "other",
      description: "Synthetic policy approval test",
    },
  });
  expect(created.status()).toBe(201);
  const device = (await created.json()) as Device;
  await signIn(page, "admin");
  const segment = await scope(page, device);
  const opener = page.getByRole("button", {
    name: "Draft baseline approval",
    exact: true,
  });
  await opener.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("combobox", { name: "Publication state", exact: true }),
  ).toBeFocused();
  const unsafe =
    "Fictional <img src=x onerror=\"document.documentElement.dataset.unsafe='yes'\">";
  await dialog
    .getByRole("button", { name: "Add approved peer", exact: true })
    .click();
  await dialog.getByLabel("Peer IP", { exact: true }).fill("2001:db8::55");
  await dialog
    .getByLabel("Configured peer label (optional)", { exact: true })
    .fill(unsafe);
  const annotation = dialog.getByRole("combobox", {
    name: "Inventory annotation (optional)",
    exact: true,
  });
  await expect(annotation.locator("option")).not.toHaveCount(1);
  await annotation.selectOption({ index: 1 });
  const peerDevice = await annotation.inputValue();
  await dialog
    .getByRole("button", { name: "Add service tuple", exact: true })
    .click();
  await dialog
    .getByRole("combobox", { name: "Service peer scope", exact: true })
    .selectOption("2001:db8::55");
  await dialog.getByLabel("Destination port", { exact: true }).fill("0");
  await accessible(page);
  await review(page);
  await accessible(page);
  await page.screenshot({ path: info.outputPath("baseline-review.png") });
  await dialog.evaluate((element) => {
    element.scrollTop = 0;
  });
  await page.screenshot({ path: info.outputPath("baseline-scope.png") });
  const first = await approve(page);
  expect([
    first.version,
    first.peers[0].peer_device_id,
    first.services[0].port,
  ]).toEqual([1, peerDevice, 0]);
  expect(
    await page.evaluate(() => document.documentElement.dataset.unsafe),
  ).toBeUndefined();
  await openDraft(page);
  await dialog
    .getByRole("combobox", { name: "Publication state", exact: true })
    .selectOption("retired");
  await review(page);
  const retired = await approve(page);
  expect([
    retired.version,
    retired.state,
    retired.peers,
    retired.services,
  ]).toEqual([2, "retired", [], []]);
  const context = await read(page, policyPath(device.id, segment));
  expect([
    context.status,
    context.reason,
    context.selected.id,
    context.selected.version,
  ]).toEqual(["not_configured", "retired", retired.id, 2]);
  await page.getByText("Approval history", { exact: true }).click();
  await page.getByRole("button", { name: /Version 1 · active/ }).click();
  await expect(
    page.getByRole("heading", {
      name: "Historical approved configuration · v1",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.locator(".historical-policy").getByText(unsafe, { exact: true }),
  ).toBeVisible();
  const original = await read(
    page,
    `/api/v1/baselines/${first.baseline_id}/revisions/${first.id}`,
  );
  expect(original).toEqual(first);
  await openDraft(page);
  await review(page);
  const empty = await approve(page);
  expect([empty.version, empty.state, empty.peers, empty.services]).toEqual([
    3,
    "active",
    [],
    [],
  ]);
  await accessible(page);
  await page.screenshot({ path: info.outputPath("baseline-history.png") });
  // The inventory page selection is still the pre-archive object. The editor
  // must check fresh scope metadata instead of trusting its cached eligibility.
  const archive = await authority.client.post(
    `/api/v1/devices/${device.id}/archive`,
    {
      headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
      data: {
        version: 1,
        rationale: "Archive fictional approval fixture after review.",
      },
    },
  );
  expect(archive.status()).toBe(200);
  await page
    .getByRole("button", { name: "Draft baseline approval", exact: true })
    .click();
  await expect(
    dialog.getByText(
      "This inventory record is archived. New baseline publication is unavailable.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Review publication", exact: true }),
  ).toHaveCount(0);
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  expect((await read(page, policyPath(device.id, segment))).reason).toBe(
    "inventory_archived",
  );
});

test("scheduled editing copies latest publication while original alert evidence remains frozen", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  const device = (await read(page, "/api/v1/devices?limit=100")).items.find(
    (item: DeviceRead): item is Device =>
      !("state" in item) && item.asset_tag === "DEV-PM-01",
  ) as Device;
  const alerts = await read(
    page,
    `/api/v1/alerts?kind=network&device_id=${device.id}&limit=100`,
  );
  const evidencePath = `/api/v1/alerts/${alerts.items[0].id}/evidence?kind=network&limit=100`;
  const evidence = await read(page, evidencePath);
  const segment = await scope(page, device);
  const before = await read(page, policyPath(device.id, segment));
  const dialog = await openDraft(page);
  await dialog
    .getByLabel("Configured peer label (optional)", { exact: true })
    .first()
    .fill("Fictional scheduled " + info.project.name);
  await dialog
    .getByLabel("Effective start (UTC, optional)", { exact: true })
    .fill("2030-01-01T00:00:00.000001Z");
  await dialog
    .getByLabel("Effective end (UTC, optional)", { exact: true })
    .fill("2031-01-01T00:00:00Z");
  await review(page);
  const published = await approve(page);
  const current = await read(page, policyPath(device.id, segment));
  expect([current.published_version, current.selected.id]).toEqual([
    before.published_version + 1,
    before.selected.id,
  ]);
  await openDraft(page);
  await expect(
    dialog.getByText(
      new RegExp(`Draft source: latest published version ${published.version}`),
    ),
  ).toBeVisible();
  await expect(
    dialog
      .getByLabel("Configured peer label (optional)", { exact: true })
      .first(),
  ).toHaveValue("Fictional scheduled " + info.project.name);
  await expect(
    dialog.getByLabel("Effective start (UTC, optional)", { exact: true }),
  ).toHaveValue("");
  await expect(
    dialog.getByLabel("Effective end (UTC, optional)", { exact: true }),
  ).toHaveValue("2031-01-01T00:00:00Z");
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  expect(await read(page, evidencePath)).toEqual(evidence);
});

for (const failure of ["response loss", "competing approval"] as const) {
  test(`a ${failure} requires current-state reconciliation without publication retry`, async ({
    page,
    authority,
  }, info) => {
    const headers = { Origin: origin, "X-CSRF-Token": authority.csrf };
    const created = await authority.client.post("/api/v1/devices", {
      headers,
      data: {
        asset_tag: "BOUNDARY-" + crypto.randomUUID().slice(0, 12).toUpperCase(),
        name: "Fictional approval boundary",
        profile: "other",
      },
    });
    expect(created.status()).toBe(201);
    const device = (await created.json()) as Device;
    await signIn(page, "admin");
    const segment = await scope(page, device);
    const target = policyPath(device.id, segment, true);
    const seed = await authority.client.post(target, {
      headers,
      data: {
        expected_version: 0,
        rationale: "Initial fictional boundary policy.",
        peers: [],
        services: [],
      },
    });
    expect(seed.status()).toBe(201);
    await page
      .getByRole("button", { name: "Refresh approved policy", exact: true })
      .click();
    await expect(page.getByText(/Latest publication: 1/)).toBeVisible();
    await openDraft(page);
    await review(page);
    let attempts = 0;
    await page.route("**/baseline/revisions?*", async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      attempts++;
      if (failure === "response loss") {
        const result = await route.fetch();
        expect(result.status()).toBe(201);
        await route.abort("failed");
      } else await route.continue();
    });
    if (failure === "competing approval") {
      const concurrent = await authority.client.post(target, {
        headers,
        data: {
          expected_version: 1,
          rationale: "Competing human approval for review.",
          peers: [],
          services: [],
        },
      });
      expect(concurrent.status()).toBe(201);
    }
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Approve publication", exact: true })
      .click();
    await expect(
      page
        .getByRole("dialog")
        .getByText(
          failure === "response loss"
            ? "The response was not confirmed."
            : "The change was not accepted.",
          { exact: true },
        ),
    ).toBeVisible();
    await expect(
      page
        .getByRole("dialog")
        .getByRole("button", { name: "Approve publication", exact: true }),
    ).toHaveCount(0);
    expect(attempts).toBe(1);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Refresh and review", exact: true })
      .click();
    await expect(page.getByText(/Latest publication: 2/)).toBeVisible();
    expect(
      (await read(page, policyPath(device.id, segment))).published_version,
    ).toBe(2);
    expect(attempts).toBe(1);
    await openDraft(page);
    await expect(
      page
        .getByRole("dialog")
        .getByText(/Draft source: latest published version 2/),
    ).toBeVisible();
    await page.keyboard.press("Escape");
    // Editor dialogs only: the sign-in dialog may open once the session ends.
    await expect(
      page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", {
        name: "Draft baseline approval",
        exact: true,
      }),
    ).toBeFocused();
  });
}

test("a corrupted initial acknowledgement cannot redirect approval history to another scope", async ({
  page,
  authority,
}) => {
  const created = await authority.client.post("/api/v1/devices", {
    headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
    data: {
      asset_tag: "RECEIPT-" + crypto.randomUUID().slice(0, 10).toUpperCase(),
      name: "Fictional receipt boundary",
      profile: "other",
    },
  });
  expect(created.status()).toBe(201);
  const device = (await created.json()) as Device;
  await signIn(page, "admin");
  const segment = await scope(page, device);
  const otherDevice = (
    await read(page, "/api/v1/devices?limit=100")
  ).items.find(
    (item: DeviceRead): item is Device =>
      !("state" in item) && item.asset_tag === "DEV-PM-01",
  ) as Device;
  const otherPolicy = await read(page, policyPath(otherDevice.id, segment));
  await openDraft(page);
  await review(page);
  let attempts = 0;
  await page.route("**/baseline/revisions?*", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts++;
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    // Negative corruption after a real committed publication; no positive
    // policy response or PostgreSQL state is fabricated.
    const result = await response.json();
    result.baseline_id = otherPolicy.baseline_id;
    await route.fulfill({ response, json: result });
  });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve publication", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  expect(attempts).toBe(1);
  const actual = await read(page, policyPath(device.id, segment));
  expect(actual.published_version).toBe(1);
  expect(actual.baseline_id).not.toBe(otherPolicy.baseline_id);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(page.getByText(/Latest publication: 1/)).toBeVisible();
  await openDraft(page);
  await expect(
    page
      .getByRole("dialog")
      .getByText(/Draft source: latest published version 1/),
  ).toBeVisible();
  expect(attempts).toBe(1);
});

test("viewer and analyst review policy but cannot publish", async ({
  page,
}) => {
  for (const role of ["viewer", "analyst"]) {
    await signIn(page, role);
    const device = (await read(page, "/api/v1/devices?limit=100")).items.find(
      (item: DeviceRead): item is Device =>
        !("state" in item) && item.asset_tag === "DEV-PM-01",
    ) as Device;
    const segment = await scope(page, device);
    await expect(
      page.getByRole("heading", { name: "Approved peers · 2", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", {
        name: "Draft baseline approval",
        exact: true,
      }),
    ).toHaveCount(0);
    const identity = await read(page, "/api/v1/auth/me");
    const forbidden = await page.request.post(
      policyPath(device.id, segment, true),
      {
        headers: { Origin: origin, "X-CSRF-Token": identity.csrf_token },
        data: {
          expected_version: 0,
          rationale: "This unauthorized approval must fail.",
          peers: [],
          services: [],
        },
      },
    );
    expect(forbidden.status()).toBe(403);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
  }
});

test("failed latest reads cannot create an empty replacement and sign-out clears the unsent draft", async ({
  page,
  context,
}) => {
  await signIn(page, "admin");
  const device = (await read(page, "/api/v1/devices?limit=100")).items.find(
    (item: DeviceRead): item is Device =>
      !("state" in item) && item.asset_tag === "DEV-PM-01",
  ) as Device;
  const segment = await scope(page, device);
  const scopeUrl = `**/api/v1/capture-segments/${segment}`;
  await page.route(scopeUrl, (route) =>
    route.fulfill({ status: 503, json: {} }),
  );
  await page
    .getByRole("button", { name: "Draft baseline approval", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: "Review publication", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Cancel", exact: true })
    .click();
  await page.unroute(scopeUrl);
  await page.route("**/baseline/revisions?*", async (route) => {
    if (
      route.request().method() === "GET" &&
      new URL(route.request().url()).searchParams.get("limit") === "1"
    )
      await route.fulfill({
        status: 503,
        json: { untrusted: "Hidden upstream details" },
      });
    else await route.continue();
  });
  await page
    .getByRole("button", { name: "Draft baseline approval", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: "Review publication", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("Hidden upstream details", { exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Cancel", exact: true })
    .click();
  await page.unroute("**/baseline/revisions?*");
  const dialog = await openDraft(page);
  await dialog
    .getByLabel("Approval rationale", { exact: true })
    .fill("Unsent fictional approval draft.");
  let attempts = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      /\/baseline\/revisions/.test(request.url())
    )
      attempts++;
  });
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
  await expect(
    page.getByText("Unsent fictional approval draft.", { exact: true }),
  ).toHaveCount(0);
  expect(attempts).toBe(0);
  await other.close();
});

test("volume approval preserves exact limits, copied drafts and immutable history", async ({
  page,
  authority,
}, info) => {
  test.setTimeout(90_000);
  const created = await authority.client.post("/api/v1/devices", {
    headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
    data: {
      asset_tag: "VOLUME-" + info.project.name.toUpperCase(),
      name: "Fictional exact-volume approval",
      profile: "other",
    },
  });
  expect(created.status()).toBe(201);
  const device = (await created.json()) as Device;
  await signIn(page, "admin");
  const segment = await scope(page, device);
  let attempts = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      request.url().includes("/baseline/revisions?")
    )
      attempts++;
  });
  const dialog = await openDraft(page);
  const limit = dialog.getByLabel("Recorded connection byte limit (optional)", {
    exact: true,
  });
  await expect(limit).toHaveValue("");
  await dialog
    .getByLabel("Approval rationale", { exact: true })
    .fill("Human approval of fictional recorded connection bytes.");
  for (const invalid of ["10000000000000000000", "0"]) {
    await limit.fill(invalid);
    await expect(limit).toHaveValue(invalid);
    await dialog
      .getByRole("button", { name: "Review publication", exact: true })
      .click();
    await expect(dialog.getByRole("alert")).toContainText(
      "1 through 9223372036854775807",
    );
    expect(attempts).toBe(0);
  }
  const exact = "9007199254740993";
  await limit.fill(exact);
  await review(page);
  await expect(
    dialog.getByText(exact + " bytes", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByText(/Both recorded counters are required/),
  ).toBeVisible();
  await accessible(page);
  await dialog.evaluate((element) => {
    element.scrollTop = 0;
  });
  await page.screenshot({
    path: info.outputPath("volume-approval-review.png"),
  });
  const first = await approve(page);
  expect(first.connection_byte_limit).toBe(exact);
  await expect(
    page
      .locator(".policy-snapshot:visible")
      .getByText(exact + " bytes", { exact: true }),
  ).toBeVisible();
  await openDraft(page);
  await expect(limit).toHaveValue(exact);
  await review(page);
  const copied = await approve(page);
  expect(copied.connection_byte_limit).toBe(exact);
  await openDraft(page);
  await expect(limit).toHaveValue(exact);
  await limit.fill("");
  await review(page);
  await expect(
    dialog.getByText("Volume detection disabled", { exact: true }),
  ).toBeVisible();
  const disabled = await approve(page);
  expect(disabled.connection_byte_limit).toBeNull();
  expect(attempts).toBe(3);
  const original = await read(
    page,
    `/api/v1/baselines/${first.baseline_id}/revisions/${first.id}`,
  );
  expect(original).toEqual(first);
  await page.getByText("Approval history", { exact: true }).click();
  await page.getByRole("button", { name: /^Version 1 · active/ }).click();
  await expect(
    page
      .locator(".historical-policy")
      .getByText(exact + " bytes", { exact: true }),
  ).toBeVisible();
  await accessible(page);
  await page
    .locator(".historical-policy")
    .getByText(exact + " bytes", { exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath("volume-policy-history.png") });
  expect(
    (await read(page, policyPath(device.id, segment))).selected
      .connection_byte_limit,
  ).toBeNull();
});

test("volume acknowledgement mismatch requires fresh review without retry", async ({
  page,
  authority,
}, info) => {
  const created = await authority.client.post("/api/v1/devices", {
    headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
    data: {
      asset_tag: "VOLUME-ACK-" + info.project.name.toUpperCase(),
      name: "Fictional volume receipt binding",
      profile: "other",
    },
  });
  expect(created.status()).toBe(201);
  const device = (await created.json()) as Device;
  await signIn(page, "admin");
  const segment = await scope(page, device);
  const dialog = await openDraft(page);
  await dialog
    .getByLabel("Recorded connection byte limit (optional)", { exact: true })
    .fill("500");
  await review(page);
  let attempts = 0;
  await page.route("**/baseline/revisions?*", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts++;
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    const committed = await response.json();
    await route.fulfill({
      response,
      json: { ...committed, connection_byte_limit: "501" },
    });
  });
  await dialog
    .getByRole("button", { name: "Approve publication", exact: true })
    .click();
  await expect(
    dialog.getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Approve publication", exact: true }),
  ).toHaveCount(0);
  expect(attempts).toBe(1);
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  expect(
    (await read(page, policyPath(device.id, segment))).selected
      .connection_byte_limit,
  ).toBe("500");
  await openDraft(page);
  await expect(
    dialog.getByLabel("Recorded connection byte limit (optional)", {
      exact: true,
    }),
  ).toHaveValue("500");
  await page.keyboard.press("Escape");
  expect(attempts).toBe(1);
});
