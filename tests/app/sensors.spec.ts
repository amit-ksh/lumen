import { readFileSync } from "node:fs";
import { request } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { openSignIn, test, expect, actorFor, type Page } from "./fixture";
import type { Sensor } from "../../apps/web/src/components/sensor-intent.ts";
import type { components } from "../../apps/web/src/lib/api/generated/schema.d.ts";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";
async function read(page: Page, path: string) {
  const response = await page.request.get(path);
  expect(response.status()).toBe(200);
  return response.json();
}
async function headers(page: Page) {
  const identity = await read(page, "/api/v1/auth/me");
  return { Origin: origin, "X-CSRF-Token": identity.csrf_token as string };
}
async function signIn(page: Page, role = "admin") {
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
async function navigate(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Sensors", exact: true })
    .click();
}
async function openSensor(page: Page, sensor: Sensor) {
  await navigate(page);
  for (let n = 0; n < 12; n++) {
    await expect(
      page.getByRole("navigation", {
        name: "Registered sensor pages",
        exact: true,
      }),
    ).toBeVisible();
    if (
      await page
        .getByRole("button", {
          name: "Review sensor " + sensor.slug,
          exact: true,
        })
        .count()
    )
      break;
    await page
      .getByRole("navigation", { name: "Registered sensor pages", exact: true })
      .getByRole("button", { name: "Next page", exact: true })
      .click();
  }
  await page
    .getByRole("button", { name: "Review sensor " + sensor.slug, exact: true })
    .click();
  await expect(
    page.getByRole("region", {
      name: "Sensor registration details",
      exact: true,
    }),
  ).toBeVisible();
}
async function seedSensor(page: Page) {
  const segment = (await read(page, "/api/v1/capture-segments?limit=100"))
    .items[0].id as string;
  const response = await page.request.post("/api/v1/sensors", {
    headers: await headers(page),
    data: {
      slug: "sensor-" + crypto.randomUUID(),
      name: "Fictional owned sensor boundary",
      capture_segment_id: segment,
      capture_mode: "fixture",
    },
  });
  expect(response.status()).toBe(201);
  return (await response.json()).sensor as Sensor;
}
async function newDraft(page: Page, slug: string, selected?: string) {
  await page
    .getByRole("button", { name: "Register sensor", exact: true })
    .click();
  const dialog = page.getByRole("dialog"),
    choices = dialog.getByRole("combobox", {
      name: "Sensor capture segment",
      exact: true,
    });
  await expect(choices).toBeVisible();
  const segment =
    selected ?? (await choices.locator("option").nth(1).getAttribute("value"))!;
  for (let n = 0; n < 12; n++) {
    await expect(choices).toBeVisible();
    if (await choices.locator(`option[value="${segment}"]`).count()) break;
    await dialog
      .getByRole("button", {
        name: "Next page of sensor capture choices",
        exact: true,
      })
      .click();
  }
  await choices.selectOption(segment);
  await dialog
    .getByRole("button", { name: "Use this sensor scope", exact: true })
    .click();
  await expect(
    dialog.getByLabel("Sensor display name", { exact: true }),
  ).toBeFocused();
  await dialog
    .getByLabel("Sensor display name", { exact: true })
    .fill("Fictional browser sensor");
  await dialog.getByLabel("Stable sensor slug", { exact: true }).fill(slug);
  return segment;
}
async function change(page: Page, action: "rename" | "rotate" | "revoke") {
  const name =
    action === "rename"
      ? "Rename sensor"
      : action === "rotate"
        ? "Rotate sensor credential"
        : "Revoke sensor credential";
  await page.getByRole("button", { name, exact: true }).click();
  await expect(
    page
      .getByRole("dialog")
      .getByLabel(
        action === "rename"
          ? "Sensor display name"
          : "Credential change rationale",
        { exact: true },
      ),
  ).toBeVisible();
}
async function review(page: Page) {
  const dialog = page.getByRole("dialog"),
    rationale = dialog.getByLabel("Credential change rationale", {
      exact: true,
    });
  if (await rationale.count())
    await rationale.fill(
      "Human approval for a fictional synthetic lab credential.",
    );
  await dialog
    .getByRole("button", { name: "Review sensor administration", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", {
      name: "Review sensor administration",
      exact: true,
    }),
  ).toBeFocused();
  await dialog.getByRole("checkbox").check();
}
async function approve(
  page: Page,
  kind: "register" | "rename" | "rotate" | "revoke",
) {
  const response = page
    .waitForResponse(
      (result) =>
        ["POST", "PATCH"].includes(result.request().method()) &&
        /\/api\/v1\/sensors(?:\/[a-f0-9-]+(?:\/(?:rotate-token|revoke-token))?)?$/.test(
          new URL(result.url()).pathname,
        ),
    )
    .then(async (result) => ({
      status: result.status(),
      body: await result.json(),
    }));
  const name =
    kind === "register"
      ? "Approve sensor registration"
      : kind === "rename"
        ? "Approve sensor name"
        : kind === "rotate"
          ? "Approve credential rotation"
          : "Approve credential revocation";
  await page
    .getByRole("dialog")
    .getByRole("button", { name, exact: true })
    .click();
  const result = await response;
  expect(result.status).toBe(kind === "register" ? 201 : 200);
  await expect(
    page.getByRole("region", {
      name: "Sensor administration result",
      exact: true,
    }),
  ).toBeVisible();
  return result.body as { sensor: Sensor; token: string } & Sensor;
}
async function closeResult(page: Page) {
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close and refresh registry", exact: true })
    .click();
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await expect(
    page.getByRole("region", {
      name: "Sensor registration details",
      exact: true,
    }),
  ).toBeVisible();
}
async function accessible(page: Page) {
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map((item) => ({
      id: item.id,
      targets: item.nodes.map((node) => node.target),
    })),
  ).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}
async function absentFromStorage(page: Page, token: string) {
  expect(
    await page.evaluate(
      (value) => JSON.stringify([localStorage, sessionStorage]).includes(value),
      token,
    ),
  ).toBe(false);
}

// Clear delivery through the real control before automatic failure diagnostics.
// The fallback removes readonly values only from this disposable page snapshot.
test.afterEach(async ({ page }) => {
  try {
    const discard = page.getByRole("button", {
      name: "Discard credential view",
      exact: true,
    });
    if (await discard.count()) await discard.click({ timeout: 2000 });
    await page.evaluate(() => {
      for (const field of document.querySelectorAll<HTMLTextAreaElement>(
        "textarea[readonly]",
      )) {
        field.value = "";
        field.textContent = "";
      }
    });
  } catch {
    /* Disposed page; no credential values or exception details are logged. */
  }
});

test("reviewed sensor lifecycle delivers once, preserves actual contact and rejects replaced credentials", async ({
  page,
}, info) => {
  // One bounded journey includes eight reviewed writes and multiple Axe passes.
  test.setTimeout(60_000);
  await signIn(page);
  await navigate(page);
  await newDraft(page, "ui-" + info.project.name);
  const dialog = page.getByRole("dialog");
  const unsafe =
    "Fictional sensor <img src=x onerror=\"document.documentElement.dataset.unsafe='yes'\">";
  await dialog.getByLabel("Sensor display name", { exact: true }).fill(unsafe);
  await dialog
    .getByLabel("Declared sensor interface (optional)", { exact: true })
    .fill("fictional-lab0");
  await accessible(page);
  await review(page);
  await accessible(page);
  await page.screenshot({ path: info.outputPath("sensor-review.png") });
  let browserHeartbeats = 0;
  page.on("request", (r) => {
    if (new URL(r.url()).pathname === "/api/v1/sensor/heartbeat")
      browserHeartbeats++;
  });
  const issued = await approve(page, "register");
  await expect(
    dialog.getByText("One-time credential hidden.", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByLabel("One-time sensor credential", { exact: true }),
  ).toHaveCount(0);
  await absentFromStorage(page, issued.token);
  expect(
    (await read(page, `/api/v1/sensors/${issued.sensor.id}`))
      .heartbeat_sequence,
  ).toBe(0);
  expect(browserHeartbeats).toBe(0);
  await accessible(page);
  await page.screenshot({
    path: info.outputPath("sensor-delivery-masked.png"),
  });
  await dialog
    .getByRole("button", { name: "Reveal credential once", exact: true })
    .click();
  expect(
    (await dialog
      .getByLabel("One-time sensor credential", { exact: true })
      .inputValue()) === issued.token,
  ).toBe(true);
  await accessible(page);
  // Isolated platform delegate, not the user's operating-system clipboard.
  await page.evaluate(() =>
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        writeText: async (value: string) => {
          document.documentElement.dataset.copiedCredentialShape = String(
            /^mgs1\.[A-Za-z0-9_-]{150}$/.test(value),
          );
        },
      },
    }),
  );
  await dialog
    .getByRole("button", { name: "Copy credential", exact: true })
    .click();
  await expect(dialog.getByText(/Credential copied\./)).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.dataset.copiedCredentialShape,
    ),
  ).toBe("true");
  await page.evaluate(() => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        writeText: async () => {
          throw new Error("Untrusted clipboard failure details");
        },
      },
    });
  });
  await dialog
    .getByRole("button", { name: "Copy credential", exact: true })
    .click();
  await expect(
    dialog.getByText(
      "Clipboard unavailable. Select the revealed credential and copy it manually.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    page.getByText("Untrusted clipboard failure details", { exact: true }),
  ).toHaveCount(0);
  await dialog
    .getByRole("button", { name: "Discard credential view", exact: true })
    .click();
  await expect(
    dialog.getByLabel("One-time sensor credential", { exact: true }),
  ).toHaveCount(0);
  await expect(
    dialog.getByRole("button", { name: "Reveal credential once", exact: true }),
  ).toHaveCount(0);
  await expect(
    dialog.getByRole("heading", {
      name: "Sensor registry response confirmed",
      exact: true,
    }),
  ).toBeFocused();
  await closeResult(page);
  expect(
    (await read(page, `/api/v1/sensors/${issued.sensor.id}`))
      .heartbeat_sequence,
  ).toBe(0);
  await absentFromStorage(page, issued.token);
  const machine = await request.newContext({ baseURL: origin });
  try {
    const nonce = crypto.randomUUID();
    const body: components["schemas"]["HeartbeatRequest"] = {
      schema_version: 1,
      reported_capture_state: "unknown",
      heartbeat_id: nonce,
      forwarder_version: "0.0.0-synthetic-test",
      capture_drops: 0,
      pending_records: 0,
    };
    const first = await machine.post("/api/v1/sensor/heartbeat", {
      headers: { Authorization: "Bearer " + issued.token },
      data: body,
    });
    expect(first.status()).toBe(200);
    const receipt = await first.json();
    await page
      .getByRole("button", { name: "Refresh sensor record", exact: true })
      .click();
    await expect(
      page.getByText("Recent contact", { exact: true }),
    ).toBeVisible();
    await expect(
      page
        .getByRole("region", {
          name: "Reported sensor diagnostics",
          exact: true,
        })
        .getByText("0.0.0-synthetic-test", { exact: true }),
    ).toBeVisible();
    await change(page, "rename");
    await dialog
      .getByLabel("Sensor display name", { exact: true })
      .fill("Fictional renamed sensor");
    await review(page);
    const renamed = await approve(page, "rename");
    expect(renamed.version).toBe(2);
    await closeResult(page);
    await change(page, "rename");
    await review(page);
    const unchanged = await approve(page, "rename");
    expect(unchanged.version).toBe(2);
    await closeResult(page);
    await change(page, "rotate");
    await review(page);
    const rotated = await approve(page, "rotate");
    expect(rotated.sensor.version).toBe(3);
    expect(rotated.token !== issued.token).toBe(true);
    await dialog
      .getByRole("button", { name: "Discard credential view", exact: true })
      .click();
    await closeResult(page);
    const rejected = await machine.post("/api/v1/sensor/heartbeat", {
      headers: { Authorization: "Bearer " + issued.token },
      data: { heartbeat_id: crypto.randomUUID() },
    });
    expect(rejected.status()).toBe(401);
    const duplicate = await machine.post("/api/v1/sensor/heartbeat", {
      headers: { Authorization: "Bearer " + rotated.token },
      data: body,
    });
    expect(duplicate.status()).toBe(200);
    const duplicateBody = await duplicate.json();
    expect([duplicateBody.outcome, duplicateBody.received_at]).toEqual([
      "duplicate",
      receipt.received_at,
    ]);
    await change(page, "revoke");
    await review(page);
    const revoked = await approve(page, "revoke");
    expect([
      revoked.version,
      revoked.credential_status,
      revoked.last_seen_at,
      revoked.heartbeat_sequence,
    ]).toEqual([4, "revoked", receipt.received_at, 1]);
    await closeResult(page);
    const invalid = await machine.post("/api/v1/sensor/heartbeat", {
      headers: { Authorization: "Bearer " + rotated.token },
      data: { heartbeat_id: crypto.randomUUID() },
    });
    expect(invalid.status()).toBe(401);
    await change(page, "revoke");
    await review(page);
    const repeated = await approve(page, "revoke");
    expect(repeated.version).toBe(4);
    await closeResult(page);
    expect(
      JSON.stringify(
        await read(page, `/api/v1/sensors/${issued.sensor.id}`),
      ).includes(issued.token),
    ).toBe(false);
    expect(browserHeartbeats).toBe(0);
    expect(
      await page.evaluate(() => document.documentElement.dataset.unsafe),
    ).toBeUndefined();
    await accessible(page);
    await page.screenshot({
      path: info.outputPath("sensor-contact-registry.png"),
    });
  } finally {
    await machine.dispose();
  }
});

for (const mode of ["pcap_replay", "live"] as const)
  test(`declared ${mode} registration starts no capture or contact`, async ({
    page,
  }, info) => {
    await signIn(page);
    await navigate(page);
    await newDraft(
      page,
      "declared-" + mode.replaceAll("_", "-") + "-" + info.project.name,
    );
    await page
      .getByRole("dialog")
      .getByRole("combobox", { name: "Declared capture mode", exact: true })
      .selectOption(mode);
    await review(page);
    const issued = await approve(page, "register");
    expect([
      issued.sensor.capture_mode,
      issued.sensor.last_seen_at,
      issued.sensor.heartbeat_sequence,
    ]).toEqual([mode, null, 0]);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Discard credential view", exact: true })
      .click();
    await closeResult(page);
    const current = await read(page, `/api/v1/sensors/${issued.sensor.id}`);
    expect([
      current.capture_mode,
      current.last_seen_at,
      current.heartbeat_sequence,
    ]).toEqual([mode, null, 0]);
  });

for (const kind of ["register", "rename", "rotate", "revoke"] as const)
  test(`lost ${kind} response requires current review without replaying a sensor mutation`, async ({
    page,
  }) => {
    await signIn(page);
    const source = kind === "register" ? undefined : await seedSensor(page);
    const slug = source?.slug ?? "lost-" + crypto.randomUUID();
    if (source) {
      await openSensor(page, source);
      await change(page, kind as "rename" | "rotate" | "revoke");
      if (kind === "rename")
        await page
          .getByRole("dialog")
          .getByLabel("Sensor display name", { exact: true })
          .fill("Fictional lost rename");
    } else {
      await navigate(page);
      await newDraft(page, slug);
    }
    await review(page);
    let attempts = 0;
    let committed: Sensor | undefined;
    const pattern = "**/api/v1/sensors**";
    await page.route(pattern, async (route) => {
      if (!["POST", "PATCH"].includes(route.request().method()))
        return route.continue();
      attempts++;
      const response = await route.fetch();
      expect(response.status()).toBe(kind === "register" ? 201 : 200);
      const body = await response.json();
      committed = (body.sensor ?? body) as Sensor;
      await route.abort("failed");
    });
    const button =
      kind === "register"
        ? "Approve sensor registration"
        : kind === "rename"
          ? "Approve sensor name"
          : kind === "rotate"
            ? "Approve credential rotation"
            : "Approve credential revocation";
    await page
      .getByRole("dialog")
      .getByRole("button", { name: button, exact: true })
      .click();
    await expect(
      page
        .getByRole("dialog")
        .getByText("The response was not confirmed.", { exact: true }),
    ).toBeVisible();
    expect(attempts).toBe(1);
    await expect(
      page.getByRole("dialog").getByRole("button", { name: /^Approve/ }),
    ).toHaveCount(0);
    await expect(
      page.getByLabel("One-time sensor credential", { exact: true }),
    ).toHaveCount(0);
    await page.unroute(pattern);
    const actual = await read(page, `/api/v1/sensors/${committed!.id}`);
    expect(actual.version).toBe(kind === "register" ? 1 : 2);
    expect(Object.hasOwn(actual, "token")).toBe(false);
    if (kind === "register")
      expect(
        (await read(page, "/api/v1/sensors?limit=100")).items.filter(
          (item: Sensor) => item.slug === slug,
        ),
      ).toHaveLength(1);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Refresh and review", exact: true })
      .click();
    // Editor dialogs only: the sign-in dialog may open once the session ends.
    await expect(
      page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
    ).toHaveCount(0);
    if (kind === "register") {
      await openSensor(page, actual);
      await change(page, "rotate");
      await review(page);
      const recovered = await approve(page, "rotate");
      expect(recovered.sensor.version).toBe(2);
      await expect(
        page.getByText("One-time credential hidden.", { exact: true }),
      ).toBeVisible();
    }
    expect(attempts).toBe(1);
  });

for (const failure of [
  "corrupted binding",
  "competing current version",
] as const)
  test(`${failure} after committed rotation cannot expose a credential`, async ({
    page,
  }) => {
    await signIn(page);
    const source = await seedSensor(page);
    await openSensor(page, source);
    await change(page, "rotate");
    await review(page);
    let attempts = 0;
    const url = `**/api/v1/sensors/${source.id}/rotate-token`;
    await page.route(url, async (route) => {
      attempts++;
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const body = await response.json();
      if (failure === "corrupted binding")
        body.sensor.capture_segment_id = crypto.randomUUID();
      else {
        const concurrent = await page.request.patch(
          `/api/v1/sensors/${source.id}`,
          {
            headers: await headers(page),
            data: { version: 2, name: "Fictional competing sensor name" },
          },
        );
        expect(concurrent.status()).toBe(200);
      }
      await route.fulfill({ response, json: body });
    });
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Approve credential rotation", exact: true })
      .click();
    await expect(
      page
        .getByRole("dialog")
        .getByText("The response was not confirmed.", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Reveal credential once", exact: true }),
    ).toHaveCount(0);
    expect(attempts).toBe(1);
    await page.unroute(url);
    expect((await read(page, `/api/v1/sensors/${source.id}`)).version).toBe(
      failure === "corrupted binding" ? 2 : 3,
    );
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Refresh and review", exact: true })
      .click();
    // Editor dialogs only: the sign-in dialog may open once the session ends.
    await expect(
      page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
    ).toHaveCount(0);
    expect(attempts).toBe(1);
  });

test("failed required reads cannot draft a sensor replacement and scope choices are paginated", async ({
  page,
}) => {
  await signIn(page);
  const source = await seedSensor(page);
  await openSensor(page, source);
  const url = `**/api/v1/sensors/${source.id}`;
  await page.route(url, (route) =>
    route.fulfill({
      status: 503,
      json: { untrusted: "Hidden sensor diagnostic" },
    }),
  );
  await page
    .getByRole("button", { name: "Rotate sensor credential", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("dialog").getByRole("button", {
      name: "Review sensor administration",
      exact: true,
    }),
  ).toHaveCount(0);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Cancel", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Rotate sensor credential", exact: true }),
  ).toBeFocused();
  await page.unroute(url);
  const proof = await headers(page);
  for (let n = 0; n < 11; n++) {
    const result = await page.request.post("/api/v1/capture-segments", {
      headers: proof,
      data: {
        slug: "sensor-page-" + crypto.randomUUID(),
        name: "Fictional sensor scope " + n,
        capture_scope:
          "Synthetic pagination scope; coverage remains unverified.",
      },
    });
    expect(result.status()).toBe(201);
  }
  const target = (
    await read(page, "/api/v1/capture-segments?limit=100")
  ).items.at(-1);
  await navigate(page);
  await newDraft(page, "scope-" + crypto.randomUUID(), target.id);
  await expect(
    page
      .getByRole("dialog")
      .getByText(`Capture segment: ${target.name} · ${target.capture_scope}`, {
        exact: true,
      }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Register sensor", exact: true }),
  ).toBeFocused();
});

test("viewer and analyst read reported sensor metadata but cannot administer credentials", async ({
  page,
}) => {
  for (const role of ["viewer", "analyst"]) {
    await signIn(page, role);
    const sensor = (await read(page, "/api/v1/sensors?limit=100"))
      .items[0] as Sensor;
    await openSensor(page, sensor);
    await expect(
      page.getByRole("region", {
        name: "Reported sensor diagnostics",
        exact: true,
      }),
    ).toBeVisible();
    for (const label of [
      "Register sensor",
      "Rename sensor",
      "Rotate sensor credential",
      "Revoke sensor credential",
    ])
      await expect(
        page.getByRole("button", { name: label, exact: true }),
      ).toHaveCount(0);
    const proof = await headers(page);
    for (const operation of ["rename", "rotate", "revoke"]) {
      const response =
        operation === "rename"
          ? await page.request.patch(`/api/v1/sensors/${sensor.id}`, {
              headers: proof,
              data: {
                version: sensor.version,
                name: "Unauthorized synthetic rename",
              },
            })
          : await page.request.post(
              `/api/v1/sensors/${sensor.id}/${operation}-token`,
              {
                headers: proof,
                data: {
                  version: sensor.version,
                  rationale: "Unauthorized synthetic credential change.",
                },
              },
            );
      expect(response.status()).toBe(403);
    }
    const forbidden = await page.request.post("/api/v1/sensors", {
      headers: proof,
      data: {
        slug: "forbidden-sensor",
        name: "Unauthorized sensor",
        capture_segment_id: sensor.capture_segment_id,
      },
    });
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

for (const changeKind of ["role", "deactivate"] as const)
  test(`${changeKind} revocation removes an already delivered credential view`, async ({
    page,
    authority,
  }) => {
    await signIn(page);
    const identity = await read(page, "/api/v1/auth/me"),
      source = await seedSensor(page);
    await openSensor(page, source);
    await change(page, "rotate");
    await review(page);
    const result = await approve(page, "rotate");
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Reveal credential once", exact: true })
      .click();
    expect(
      (await page
        .getByLabel("One-time sensor credential", { exact: true })
        .inputValue()) === result.token,
    ).toBe(true);
    const changed = await authority.client.patch(
      `/api/v1/users/${identity.user.id}`,
      {
        headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
        data: {
          version: identity.user.version,
          ...(changeKind === "role" ? { role: "viewer" } : { active: false }),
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
    await absentFromStorage(page, result.token);
  });

test("cross-tab sign-out clears masked credential delivery without later retrieval", async ({
  page,
  context,
}) => {
  await signIn(page);
  const source = await seedSensor(page);
  await openSensor(page, source);
  await change(page, "rotate");
  await review(page);
  const result = await approve(page, "rotate");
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
  await absentFromStorage(page, result.token);
  await other.close();
});
