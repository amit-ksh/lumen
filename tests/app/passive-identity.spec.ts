import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { request as playwrightRequest } from "@playwright/test";
import { actorFor, openSignIn, test, expect, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";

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
async function accessible(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}
function unique() {
  return crypto.randomUUID().replaceAll("-", "").slice(0, 10);
}

test("viewers cannot reach passive identity settings, bindings or observations", async ({
  page,
}) => {
  await signIn(page, "viewer");
  for (const path of [
    "/api/v1/identity/settings",
    "/api/v1/device-bindings",
    "/api/v1/identity-observations",
  ])
    expect((await page.request.get(path)).status(), path).toBe(403);
});

test("passive identity is off by default; an administrator enables it and ID alerts render literally", async ({
  page,
  authority,
}) => {
  const headers = { Origin: origin, "X-CSRF-Token": authority.csrf };
  const post = async (path: string, data: unknown) => {
    const response = await authority.client.post(path, { headers, data });
    expect(response.status(), path).toBeLessThan(300);
    return response.json();
  };
  const id = unique();
  const segment = await post("/api/v1/capture-segments", {
    slug: "idn-" + id,
    name: "Fictional identity segment " + id,
    capture_scope: "Synthetic identity fixture segment only, no live capture",
  });
  const deviceName = "Fictional identity client " + id;
  const device = await post("/api/v1/devices", {
    asset_tag: "IDN-" + id.toUpperCase(),
    name: deviceName,
    profile: "other",
  });
  const octets = [
    1 + Math.floor(Math.random() * 250),
    1 + Math.floor(Math.random() * 250),
  ];
  const address = `198.19.${octets[0]}.${octets[1]}`;
  const moved = `198.19.${octets[0]}.${(octets[1] % 250) + 2}`;
  await post("/api/v1/device-mappings", {
    device_id: device.id,
    capture_segment_id: segment.id,
    address,
    identity_confidence: "high",
    rationale: "Fictional isolated identity lab mapping",
  });
  const mac = "02:00:5e:" + id.slice(0, 6).replace(/(..)(..)(..)/, "$1:$2:$3");
  const rival = "02:aa:5e:00:00:" + id.slice(0, 2);
  const sensor = await post("/api/v1/sensors", {
    slug: "idn-" + id,
    name: "Fictional identity sensor " + id,
    capture_segment_id: segment.id,
    capture_mode: "fixture",
  });
  const machine = await playwrightRequest.newContext({
    baseURL: origin,
    extraHTTPHeaders: { Authorization: "Bearer " + sensor.token },
  });
  const now = Math.floor(Date.now() / 1000) + 30;
  const rows = [
    ["dhcp_lease", mac, address, 0],
    ["dhcp_lease", mac, moved, 20],
    ["arp_observation", rival, "198.19.0.200", 40],
    ["arp_observation", mac, "198.19.0.200", 60],
  ] as const;
  const ingest = (batch: string) =>
    machine.post("/api/v1/ingest/zeek/identity", {
      data: {
        batch_id: batch,
        records: rows.map(([kind, hw, ip, offset], index) => ({
          stable_record_key: `e2e-${id}-${index}`,
          zeek_json: JSON.stringify({
            ts: now + offset,
            uid: `E2eId${id}${index}`,
            kind,
            mac: hw,
            ip,
            ...(kind === "dhcp_lease" ? { lease_seconds: 3600 } : {}),
          }),
        })),
      },
    });
  try {
    // Off by default: the API refuses and stores nothing.
    const refused = await ingest(crypto.randomUUID());
    expect(refused.status()).toBe(409);
    expect((await refused.json()).error.code).toBe(
      "identity_enrichment_disabled",
    );

    await signIn(page);
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Settings", exact: true })
      .click();
    const panel = page.getByRole("region", {
      name: "Passive identity (synthetic fixtures)",
    });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("status")).toContainText("Off");
    await panel
      .getByRole("button", { name: "Turn passive identity on", exact: true })
      .click();
    await expect(panel.getByRole("status")).toContainText("On");
    // The workspace switch alone is not enough; the sensor must opt in too.
    expect((await ingest(crypto.randomUUID())).status()).toBe(409);
    await panel
      .getByRole("button", {
        name: `Opt in, passive identity, sensor ${sensor.sensor.name}`,
      })
      .click();
    await expect(
      panel.getByRole("button", {
        name: `Remove opt-in, passive identity, sensor ${sensor.sensor.name}`,
      }),
    ).toBeVisible();
    await accessible(page);

    // Approve the binding through the API, then ingest after its start time.
    await post("/api/v1/device-bindings", {
      device_id: device.id,
      capture_segment_id: segment.id,
      mac,
      rationale: "Fictional isolated identity lab binding",
    });
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const batch = crypto.randomUUID();
    const accepted = await ingest(batch);
    expect(accepted.status()).toBe(200);
    expect((await accepted.json()).accepted_count).toBe(rows.length);
    expect((await (await ingest(batch)).json()).duplicate_count).toBe(
      rows.length,
    );

    // The device page lists the binding and the passive observations with their method badge.
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Devices", exact: true })
      .click();
    await page.getByText(deviceName, { exact: true }).first().click();
    const bindings = page.getByRole("region", {
      name: "Approved hardware bindings",
    });
    await expect(bindings).toBeVisible();
    await expect(bindings).toContainText(mac);
    await expect(bindings).toContainText("DHCP lease · confidence medium");
    await accessible(page);

    // ID-001 and ID-002 arrive in the unified alert list; hardware addresses render as text.
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Alerts", exact: true })
      .click();
    await page
      .getByRole("combobox", { name: "Rule", exact: true })
      .selectOption("ID-002");
    await page
      .getByRole("button", { name: "Apply alerts filters", exact: true })
      .click();
    const table = page.getByRole("region", {
      name: "Alert records",
      exact: true,
    });
    await table
      .getByRole("button", { name: /Review alert/ })
      .first()
      .click();
    const facts = page.getByRole("region", {
      name: "Original investigative evidence",
    });
    await expect(facts).toBeVisible();
    await expect(facts).toContainText(mac);
    await expect(facts).toContainText(rival);
    await expect(facts).toContainText("Witness snapshot");
    await expect(facts).toContainText("not a confirmed compromise");
    expect(await facts.locator("img, script, a, iframe").count()).toBe(0);
    await accessible(page);
  } finally {
    // Leave the shared lab with the default, whatever happened above.
    const settings = await authority.client.get("/api/v1/identity/settings");
    const current = await settings.json();
    if (current.enabled)
      await authority.client.patch("/api/v1/identity/settings", {
        headers,
        data: { workspace_version: current.workspace_version, enabled: false },
      });
    await machine.dispose();
  }
});
