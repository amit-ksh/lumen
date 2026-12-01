import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import {
  openSignIn,
  test,
  expect,
  actorFor,
  captureJson,
  type Page,
} from "./fixture";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";
type DeviceRead = Outputs["device_detail_api_v1_devices__device_id__get"];
type Device = Outputs["create_device_api_v1_devices_post"];
type Mapping = Outputs["create_mapping_api_v1_device_mappings_post"];
type Revision =
  Outputs["publish_mapping_api_v1_device_mappings__mapping_id__revisions_post"];
async function read(page: Page, path: string) {
  const result = await page.request.get(path);
  expect(result.status()).toBe(200);
  return result.json();
}
async function headers(page: Page) {
  const identity = await read(page, "/api/v1/auth/me");
  return { Origin: origin, "X-CSRF-Token": identity.csrf_token as string };
}
async function signIn(page: Page, role: string) {
  const actor = await actorFor(page, role);
  // Model a user opening the tab. Hidden tabs intentionally defer session restore.
  await openSignIn(page);
  await expect
    .poll(() => page.evaluate(() => document.visibilityState))
    .toBe("visible");
  try {
    await page
      .getByLabel("Workspace", { exact: true })
      .fill(accounts.workspace);
  } catch (error) {
    // No input values, cookies, headers or response bodies enter diagnostics.
    console.log(
      "sign_in_restore_state",
      JSON.stringify(
        await page.evaluate(() => ({
          hidden: document.hidden,
          visibility: document.visibilityState,
          focus: document.hasFocus(),
          document: document.readyState,
          resources: performance
            .getEntriesByType("resource")
            .filter(
              (entry) =>
                entry.name.includes("/_next/") ||
                new URL(entry.name).pathname === "/api/v1/auth/me",
            )
            .map((entry) => ({
              path: new URL(entry.name).pathname,
              duration: entry.duration,
              status: (
                entry as PerformanceResourceTiming & { responseStatus?: number }
              ).responseStatus,
            })),
        })),
      ),
    );
    throw error;
  }
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function navigate(page: Page, name: string) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name, exact: true })
    .click();
}
async function openDevice(page: Page, device: Device) {
  await navigate(page, "Devices");
  for (let pages = 0; pages < 10; pages++) {
    await expect(page.getByRole("table")).toBeVisible();
    if (
      await page
        .getByRole("button", {
          name: "Review " + device.asset_tag,
          exact: true,
        })
        .count()
    )
      break;
    await page
      .getByRole("navigation", { name: "Result pages", exact: true })
      .getByRole("button", { name: "Next page", exact: true })
      .click();
  }
  await page
    .getByRole("button", { name: "Review " + device.asset_tag, exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Static identity configuration",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", {
      name: "Static mappings pages",
      exact: true,
    }),
  ).toBeVisible();
}
async function newDraft(page: Page, selected?: string) {
  await page
    .getByRole("button", { name: "Create static mapping", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  const chooser = dialog.getByRole("combobox", {
    name: "Mapping capture segment",
    exact: true,
  });
  await expect(chooser).toBeVisible();
  const segment =
    selected ?? (await chooser.locator("option").nth(1).getAttribute("value"))!;
  for (let pages = 0; pages < 12; pages++) {
    await expect(chooser).toBeVisible();
    if (await chooser.locator(`option[value="${segment}"]`).count()) break;
    await dialog
      .getByRole("button", {
        name: "Next page of mapping capture choices",
        exact: true,
      })
      .click();
  }
  await chooser.selectOption(segment);
  await dialog
    .getByRole("button", { name: "Use this capture scope", exact: true })
    .click();
  await expect(
    dialog.getByLabel("Mapping host IP", { exact: true }),
  ).toBeVisible();
  return segment;
}
async function editDraft(page: Page, id: string) {
  const row = page
    .locator(".history-block")
    .filter({ hasText: "Mapping reference " + id });
  await expect(row).toBeVisible();
  await row
    .getByRole("button", { name: "Draft mapping revision", exact: true })
    .click();
  await expect(
    page.getByRole("dialog").getByLabel("Mapping host IP", { exact: true }),
  ).toBeVisible();
}
async function review(
  page: Page,
  rationale = "Human approval of fictional static identity.",
) {
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Mapping approval rationale", { exact: true })
    .fill(rationale);
  await dialog
    .getByRole("button", { name: "Review mapping approval", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", {
      name: "Review static identity approval",
      exact: true,
    }),
  ).toBeFocused();
  await dialog.getByRole("checkbox").check();
}
async function approve(page: Page, existing: true): Promise<Revision>;
async function approve(page: Page, existing?: false): Promise<Mapping>;
async function approve(page: Page, existing = false) {
  const result = await captureJson(
    page,
    "POST",
    (url) =>
      /\/api\/v1\/device-mappings(?:\/[a-f0-9-]+\/revisions)?$/.test(
        url.pathname,
      ),
    () =>
      page
        .getByRole("dialog")
        .getByRole("button", {
          name: existing ? "Approve mapping revision" : "Approve new mapping",
          exact: true,
        })
        .click(),
  );
  expect(result.status).toBe(201);
  const body = result.body as Mapping | Revision;
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await expect(
    page.getByText(/Mapping approval verified at publication version/),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", {
      name: "Static mappings pages",
      exact: true,
    }),
  ).toBeVisible();
  return body;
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
async function seedMapping(
  page: Page,
  device: Device,
  address = "2001:db8::61",
) {
  const segment = (await read(page, "/api/v1/capture-segments?limit=100"))
    .items[0].id as string;
  const response = await page.request.post("/api/v1/device-mappings", {
    headers: await headers(page),
    data: {
      device_id: device.id,
      capture_segment_id: segment,
      address,
      identity_confidence: "medium",
      effective_from: null,
      rationale: "Initial fictional browser identity approval.",
    },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as Outputs["create_mapping_api_v1_device_mappings_post"];
}

test("administrator creates safe capture documentation and immediate, scheduled and retired mapping history", async ({
  page,
  mappingDevice,
}, info) => {
  await signIn(page, "admin");
  await navigate(page, "Capture segments");
  await page
    .getByRole("button", { name: "Create capture segment", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByLabel("Capture segment slug", { exact: true }),
  ).toBeFocused();
  const unsafe =
    "Fictional <img src=x onerror=\"document.documentElement.dataset.unsafe='yes'\">";
  await dialog
    .getByLabel("Capture segment slug", { exact: true })
    .fill("identity-" + info.project.name + "-" + crypto.randomUUID());
  await dialog.getByLabel("Capture segment name", { exact: true }).fill(unsafe);
  await dialog
    .getByLabel("Declared synthetic capture scope", { exact: true })
    .fill(
      "Synthetic fixture boundary only; live capture coverage is unverified.",
    );
  await accessible(page);
  await dialog
    .getByRole("button", { name: "Review capture segment", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", {
      name: "Review capture segment",
      exact: true,
    }),
  ).toBeFocused();
  await dialog.getByRole("checkbox").check();
  await accessible(page);
  const response = await captureJson(
    page,
    "POST",
    (url) => url.pathname === "/api/v1/capture-segments",
    () =>
      dialog
        .getByRole("button", { name: "Approve capture segment", exact: true })
        .click(),
  );
  expect(response.status).toBe(201);
  const scope =
    response.body as Outputs["create_segment_api_v1_capture_segments_post"];
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(/Capture segment verified:/)).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.dataset.unsafe),
  ).toBeUndefined();
  await page.screenshot({ path: info.outputPath("capture-segments.png") });
  await openDevice(page, mappingDevice);
  await newDraft(page, scope.id);
  await dialog
    .getByLabel("Mapping host IP", { exact: true })
    .fill("2001:db8::55");
  await dialog
    .getByRole("combobox", {
      name: "Configured identity confidence",
      exact: true,
    })
    .selectOption("medium");
  await accessible(page);
  await review(page);
  await accessible(page);
  await dialog.evaluate((element) => {
    element.scrollTop = 0;
  });
  await page.screenshot({ path: info.outputPath("mapping-review.png") });
  await dialog
    .getByRole("button", { name: "Approve new mapping", exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath("mapping-controls.png") });
  const mapping = await approve(page);
  const first = (
    await read(
      page,
      `/api/v1/device-mappings/${mapping.id}/revisions?limit=100`,
    )
  ).items[0];
  expect(first.effective_from).toBe(first.recorded_at);
  expect(first.identity_confidence).toBe("medium");
  await editDraft(page, mapping.id);
  await dialog
    .getByLabel("Mapping host IP", { exact: true })
    .fill("2001:db8::56");
  await dialog
    .getByLabel("Mapping effective start (UTC, optional)", { exact: true })
    .fill("2030-01-01T00:00:00.000001Z");
  await review(page);
  const future = await approve(page, true);
  expect(future.version).toBe(2);
  await editDraft(page, mapping.id);
  await expect(
    dialog.getByLabel("Mapping host IP", { exact: true }),
  ).toHaveValue("2001:db8::56");
  await expect(
    dialog.getByLabel("Mapping effective start (UTC, optional)", {
      exact: true,
    }),
  ).toHaveValue("");
  await dialog
    .getByRole("combobox", { name: "Mapping publication state", exact: true })
    .selectOption("retired");
  await review(page);
  const retired = await approve(page, true);
  expect([retired.version, retired.state, retired.effective_from]).toEqual([
    3,
    "retired",
    retired.recorded_at,
  ]);
  const history = await read(
    page,
    `/api/v1/device-mappings/${mapping.id}/revisions?limit=100`,
  );
  expect(history.items).toEqual([first, future, retired]);
  await accessible(page);
  await page.screenshot({ path: info.outputPath("mapping-history.png") });
});

for (const failure of [
  "create response loss",
  "revision response loss",
  "post-commit read failure",
] as const) {
  test(`${failure} never retries a mapping operation`, async ({
    page,
    mappingDevice,
  }) => {
    await signIn(page, "admin");
    const existing =
      failure === "revision response loss"
        ? await seedMapping(page, mappingDevice, "2001:db8::62")
        : undefined;
    await openDevice(page, mappingDevice);
    if (existing) await editDraft(page, existing.id);
    else {
      await newDraft(page);
      await page
        .getByRole("dialog")
        .getByLabel("Mapping host IP", { exact: true })
        .fill("2001:db8::63");
      await page
        .getByRole("dialog")
        .getByRole("combobox", {
          name: "Configured identity confidence",
          exact: true,
        })
        .selectOption("low");
    }
    await review(page);
    let attempts = 0,
      committed: string | undefined;
    await page.route("**/api/v1/device-mappings**", async (route) => {
      if (route.request().method() === "POST") {
        attempts++;
        const result = await route.fetch();
        expect(result.status()).toBe(201);
        const body = await result.json();
        committed = existing ? body.mapping_id : body.id;
        if (failure === "post-commit read failure")
          await route.fulfill({ response: result });
        else await route.abort("failed");
      } else if (
        failure === "post-commit read failure" &&
        committed &&
        new URL(route.request().url()).pathname ===
          `/api/v1/device-mappings/${committed}`
      )
        await route.fulfill({ status: 503, json: {} });
      else await route.continue();
    });
    await page
      .getByRole("dialog")
      .getByRole("button", {
        name: existing ? "Approve mapping revision" : "Approve new mapping",
        exact: true,
      })
      .click();
    await expect(
      page
        .getByRole("dialog")
        .getByText("The response was not confirmed.", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("dialog").getByRole("button", { name: /^Approve/ }),
    ).toHaveCount(0);
    expect(attempts).toBe(1);
    expect(committed).toBeTruthy();
    await page.unroute("**/api/v1/device-mappings**");
    const actual = await read(page, `/api/v1/device-mappings/${committed}`);
    expect(actual.version).toBe(existing ? 2 : 1);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Refresh and review", exact: true })
      .click();
    await expect(
      page.getByRole("navigation", {
        name: "Static mappings pages",
        exact: true,
      }),
    ).toBeVisible();
    await editDraft(page, actual.id);
    await expect(
      page
        .getByRole("dialog")
        .getByText(
          new RegExp(
            `Draft source: latest published version ${actual.version}`,
          ),
        ),
    ).toBeVisible();
    expect(attempts).toBe(1);
  });
}

test("competing mapping approval requires new human review without replaying the draft", async ({
  page,
  mappingDevice,
}) => {
  await signIn(page, "admin");
  const mapping = await seedMapping(page, mappingDevice, "2001:db8::64");
  await openDevice(page, mappingDevice);
  await editDraft(page, mapping.id);
  await review(page);
  const concurrent = await page.request.post(
    `/api/v1/device-mappings/${mapping.id}/revisions`,
    {
      headers: await headers(page),
      data: {
        version: 1,
        state: "active",
        address: "2001:db8::65",
        identity_confidence: "low",
        effective_from: null,
        rationale: "Competing fictional human configuration approval.",
      },
    },
  );
  expect(concurrent.status()).toBe(201);
  let attempts = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname ===
        `/api/v1/device-mappings/${mapping.id}/revisions`
    )
      attempts++;
  });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve mapping revision", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("The change was not accepted.", { exact: true }),
  ).toBeVisible();
  expect(attempts).toBe(1);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(
    page.getByRole("navigation", {
      name: "Static mappings pages",
      exact: true,
    }),
  ).toBeVisible();
  await editDraft(page, mapping.id);
  await expect(
    page.getByRole("dialog").getByLabel("Mapping host IP", { exact: true }),
  ).toHaveValue("2001:db8::65");
  expect(attempts).toBe(1);
});

test("mapping publication preserves original event evidence and configured history", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  const device = (await read(page, "/api/v1/devices?limit=100")).items.find(
    (item: DeviceRead): item is Device =>
      !("state" in item) && item.asset_tag === "DEV-PM-01",
  ) as Device;
  const events = await read(
    page,
    `/api/v1/events?device_id=${device.id}&limit=100`,
  );
  const mapping = (
    await read(page, `/api/v1/device-mappings?device_id=${device.id}&limit=100`)
  ).items[0];
  await openDevice(page, device);
  await editDraft(page, mapping.id);
  await page
    .getByRole("dialog")
    .getByLabel("Mapping host IP", { exact: true })
    .fill(info.project.name === "desktop" ? "2001:db8::80" : "2001:db8::81");
  await page
    .getByRole("dialog")
    .getByLabel("Mapping effective start (UTC, optional)", { exact: true })
    .fill("2030-01-01T00:00:00Z");
  await review(page);
  await approve(page, true);
  expect(
    await read(page, `/api/v1/events?device_id=${device.id}&limit=100`),
  ).toEqual(events);
  await expect(
    page
      .locator(".history-item")
      .filter({ hasText: "v1 · active" })
      .getByText("Configured identity confidence:"),
  ).toContainText("high");
});

test("capture chooser pages retain the selected scope and failed parent reads cannot create a replacement", async ({
  page,
  mappingDevice,
}) => {
  await signIn(page, "admin");
  const proof = await headers(page);
  for (let n = 0; n < 11; n++) {
    const result = await page.request.post("/api/v1/capture-segments", {
      headers: proof,
      data: {
        slug: "page-" + crypto.randomUUID(),
        name: "Fictional paginated scope " + n,
        capture_scope: "Synthetic pagination metadata only; no live coverage.",
      },
    });
    expect(result.status()).toBe(201);
  }
  const all = await read(page, "/api/v1/capture-segments?limit=100");
  const selected = all.items.at(-1);
  await openDevice(page, mappingDevice);
  const id = await newDraft(page, selected.id);
  expect(id).toBe(selected.id);
  await expect(
    page
      .getByRole("dialog")
      .getByText(
        `Capture segment: ${selected.name} · ${selected.capture_scope}`,
        { exact: true },
      ),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  const mapping = await seedMapping(page, mappingDevice, "2001:db8::66");
  await openDevice(page, mappingDevice);
  const url = `**/api/v1/device-mappings/${mapping.id}`;
  await page.route(url, (route) =>
    route.fulfill({
      status: 503,
      json: { untrusted: "Hidden diagnostic details" },
    }),
  );
  await page
    .locator(".history-block")
    .filter({ hasText: mapping.id })
    .getByRole("button", { name: "Draft mapping revision", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: "Review mapping approval", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("Hidden diagnostic details", { exact: true }),
  ).toHaveCount(0);
  await page.unroute(url);
});

test("viewer and analyst can read mappings and scopes but cannot administer them", async ({
  page,
}) => {
  for (const role of ["viewer", "analyst"]) {
    await signIn(page, role);
    const device = (await read(page, "/api/v1/devices?limit=100")).items.find(
      (item: DeviceRead): item is Device =>
        !("state" in item) && item.asset_tag === "DEV-PM-01",
    ) as Device;
    await openDevice(page, device);
    await expect(
      page.getByRole("button", { name: "Create static mapping", exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Draft mapping revision", exact: true }),
    ).toHaveCount(0);
    const mapping = (
      await read(
        page,
        `/api/v1/device-mappings?device_id=${device.id}&limit=100`,
      )
    ).items[0];
    const result = await page.request.post(
      `/api/v1/device-mappings/${mapping.id}/revisions`,
      {
        headers: await headers(page),
        data: {
          version: mapping.version,
          state: "active",
          address: "2001:db8::99",
          identity_confidence: "low",
          effective_from: null,
          rationale: "Unauthorized approval must not be accepted.",
        },
      },
    );
    expect(result.status()).toBe(403);
    await navigate(page, "Capture segments");
    await expect(
      page.getByRole("button", { name: "Create capture segment", exact: true }),
    ).toHaveCount(0);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
  }
});

test("a schema-valid corrupted mapping acknowledgement cannot report a different approval", async ({
  page,
  mappingDevice,
}) => {
  await signIn(page, "admin");
  const mapping = await seedMapping(page, mappingDevice, "2001:db8::70");
  await openDevice(page, mappingDevice);
  await editDraft(page, mapping.id);
  await review(page);
  let attempts = 0;
  const url = `**/api/v1/device-mappings/${mapping.id}/revisions`;
  await page.route(url, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts++;
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    const result = await response.json();
    result.address = "2001:db8::71";
    // Corrupt only the acknowledgement after the actual committed publication.
    await route.fulfill({ response, json: result });
  });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve mapping revision", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(/Mapping approval verified at publication version/),
  ).toHaveCount(0);
  expect(attempts).toBe(1);
  await page.unroute(url);
  const actual = await read(
    page,
    `/api/v1/device-mappings/${mapping.id}/revisions?limit=100`,
  );
  expect(actual.items.at(-1).address).toBe("2001:db8::70");
  expect(actual.items.at(-1).version).toBe(2);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(
    page.getByRole("navigation", {
      name: "Static mappings pages",
      exact: true,
    }),
  ).toBeVisible();
  await editDraft(page, mapping.id);
  await expect(
    page.getByRole("dialog").getByLabel("Mapping host IP", { exact: true }),
  ).toHaveValue("2001:db8::70");
  expect(attempts).toBe(1);
});

test("lost capture creation response requires record review without a duplicate create", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  await navigate(page, "Capture segments");
  await page
    .getByRole("button", { name: "Create capture segment", exact: true })
    .click();
  const dialog = page.getByRole("dialog"),
    slug = "lost-capture-" + info.project.name;
  await dialog.getByLabel("Capture segment slug", { exact: true }).fill(slug);
  await dialog
    .getByLabel("Capture segment name", { exact: true })
    .fill("Fictional uncertain capture creation");
  await dialog
    .getByLabel("Declared synthetic capture scope", { exact: true })
    .fill("Synthetic documentation only; capture coverage unverified.");
  await dialog
    .getByRole("button", { name: "Review capture segment", exact: true })
    .click();
  await dialog.getByRole("button", { name: "Edit draft", exact: true }).click();
  await expect(
    dialog.getByLabel("Capture segment slug", { exact: true }),
  ).toBeFocused();
  await dialog
    .getByRole("button", { name: "Review capture segment", exact: true })
    .click();
  await dialog.getByRole("checkbox").check();
  let attempts = 0;
  const url = "**/api/v1/capture-segments";
  await page.route(url, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts++;
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    await route.abort("failed");
  });
  await dialog
    .getByRole("button", { name: "Approve capture segment", exact: true })
    .click();
  await expect(
    dialog.getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", {
      name: "Approve capture segment",
      exact: true,
    }),
  ).toHaveCount(0);
  expect(attempts).toBe(1);
  await page.unroute(url);
  expect(
    (await read(page, "/api/v1/capture-segments?limit=100")).items.filter(
      (item: { slug: string }) => item.slug === slug,
    ),
  ).toHaveLength(1);
  await dialog
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  expect(attempts).toBe(1);
});

test("archived-after-selection inventory cannot initialize a new mapping", async ({
  page,
}) => {
  await signIn(page, "admin");
  const created = await page.request.post("/api/v1/devices", {
    headers: await headers(page),
    data: {
      asset_tag: "ARCHIVE-" + crypto.randomUUID().toUpperCase(),
      name: "Fictional archived mapping boundary",
      profile: "other",
    },
  });
  expect(created.status()).toBe(201);
  const device = (await created.json()) as Device;
  await openDevice(page, device);
  const archived = await page.request.post(
    `/api/v1/devices/${device.id}/archive`,
    {
      headers: await headers(page),
      data: {
        version: device.version,
        rationale: "Human archive of fictional browser inventory.",
      },
    },
  );
  expect(archived.status()).toBe(200);
  await page
    .getByRole("button", { name: "Create static mapping", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText(
        "This inventory record is archived. New mapping approvals are unavailable.",
        { exact: true },
      ),
  ).toBeVisible();
  await expect(
    page.getByRole("dialog").getByLabel("Mapping host IP", { exact: true }),
  ).toHaveCount(0);
  expect(
    (
      await read(
        page,
        `/api/v1/device-mappings?device_id=${device.id}&limit=100`,
      )
    ).items,
  ).toEqual([]);
});

for (const change of ["role", "deactivate"] as const) {
  test(`current ${change} revocation clears a reviewed administrator mapping draft`, async ({
    page,
    authority,
    mappingDevice,
  }) => {
    await signIn(page, "admin");
    const identity = await read(page, "/api/v1/auth/me");
    await openDevice(page, mappingDevice);
    await newDraft(page);
    await page
      .getByRole("dialog")
      .getByLabel("Mapping host IP", { exact: true })
      .fill("2001:db8::72");
    await page
      .getByRole("dialog")
      .getByRole("combobox", {
        name: "Configured identity confidence",
        exact: true,
      })
      .selectOption("low");
    await review(page);
    let attempts = 0;
    page.on("request", (request) => {
      if (
        request.method() === "POST" &&
        request.url().includes("/api/v1/device-mappings")
      )
        attempts++;
    });
    const changed = await authority.client.patch(
      `/api/v1/users/${identity.user.id}`,
      {
        headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
        data: {
          version: identity.user.version,
          ...(change === "role" ? { role: "viewer" } : { active: false }),
        },
      },
    );
    expect(changed.status()).toBe(200);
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
    expect(attempts).toBe(0);
  });
}

test("cross-tab sign-out removes an unsent static mapping approval", async ({
  page,
  context,
  mappingDevice,
}) => {
  await signIn(page, "admin");
  await openDevice(page, mappingDevice);
  await newDraft(page);
  await page
    .getByRole("dialog")
    .getByLabel("Mapping approval rationale", { exact: true })
    .fill("Unsent synthetic static identity draft.");
  let attempts = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      request.url().includes("/api/v1/device-mappings")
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
  expect(attempts).toBe(0);
  await other.close();
});
