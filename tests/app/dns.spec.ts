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

test("viewers cannot reach DNS names, settings or the DNS panels", async ({
  page,
}) => {
  await signIn(page, "viewer");
  await expect(
    page.getByRole("button", { name: "Network events", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Settings", exact: true }),
  ).toHaveCount(0);
  for (const path of ["/api/v1/dns/settings", "/api/v1/events/dns"])
    expect((await page.request.get(path)).status()).toBe(403);
});

test("DNS enrichment is off by default; an administrator enables it and alert evidence renders literally", async ({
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
    slug: "dns-" + id,
    name: "Fictional DNS segment " + id,
    capture_scope: "Synthetic DNS fixture segment only, no live capture",
  });
  const device = await post("/api/v1/devices", {
    asset_tag: "DNS-" + id.toUpperCase(),
    name: "Fictional DNS client",
    profile: "other",
  });
  const octets = [
    1 + Math.floor(Math.random() * 250),
    1 + Math.floor(Math.random() * 250),
  ];
  const address = `198.18.${octets[0]}.${octets[1]}`;
  await post("/api/v1/device-mappings", {
    device_id: device.id,
    capture_segment_id: segment.id,
    address,
    identity_confidence: "high",
    rationale: "Fictional isolated DNS lab mapping",
  });
  const baselinePath = `/api/v1/devices/${device.id}/baseline/revisions?capture_segment_id=${segment.id}`;
  const revision = await post(baselinePath, {
    expected_version: 0,
    rationale: "Reviewed fictional DNS lab policy",
    peers: [],
    services: [],
    approved_domains: ["Corp.Example.TEST"],
  });
  expect(
    revision.approved_domains.map((item: { suffix: string }) => item.suffix),
  ).toEqual(["corp.example.test"]);
  const sensor = await post("/api/v1/sensors", {
    slug: "dns-" + id,
    name: "Fictional DNS sensor " + id,
    capture_segment_id: segment.id,
    capture_mode: "fixture",
  });
  const machine = await playwrightRequest.newContext({
    baseURL: origin,
    extraHTTPHeaders: { Authorization: "Bearer " + sensor.token },
  });
  const now = Math.floor(Date.now() / 1000) + 5;
  const names = [
    "updates.vendor-lab.test",
    "evilcorp.example.test",
    "_script_.test",
    "xn--e1afmkfd.test",
    "api.corp.example.test",
  ];
  const ingest = (batch: string) =>
    machine.post("/api/v1/ingest/zeek/dns", {
      data: {
        batch_id: batch,
        records: names.map((query, index) => ({
          stable_record_key: `e2e-${id}-${index}`,
          zeek_json: JSON.stringify({
            ts: now + index,
            uid: `E2eDns${id}${index}`,
            "id.orig_h": address,
            "id.resp_h": "198.51.100.53",
            "id.resp_p": 53,
            proto: "udp",
            query,
            qtype_name: "A",
            rcode_name: "NOERROR",
            answers: ["203.0.113.9"],
          }),
        })),
      },
    });
  try {
    // Off by default: the API refuses and stores nothing.
    const refused = await ingest(crypto.randomUUID());
    expect(refused.status()).toBe(409);
    expect((await refused.json()).error.code).toBe("dns_enrichment_disabled");

    await signIn(page);
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Settings", exact: true })
      .click();
    const panel = page.getByRole("region", {
      name: "DNS enrichment (synthetic fixtures)",
    });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("status")).toContainText("Off");
    await panel
      .getByRole("button", { name: "Turn DNS enrichment on", exact: true })
      .click();
    await expect(panel.getByRole("status")).toContainText("On");
    // The workspace switch alone is not enough; the sensor must opt in too.
    expect((await ingest(crypto.randomUUID())).status()).toBe(409);
    await panel
      .getByRole("button", { name: `Opt in sensor ${sensor.sensor.name}` })
      .click();
    await expect(
      panel.getByRole("button", {
        name: `Remove opt-in for sensor ${sensor.sensor.name}`,
      }),
    ).toBeVisible();
    await accessible(page);

    const batch = crypto.randomUUID();
    const accepted = await ingest(batch);
    expect(accepted.status()).toBe(200);
    expect((await accepted.json()).accepted_count).toBe(names.length);
    const replay = await (await ingest(batch)).json();
    expect(replay.duplicate_count).toBe(names.length);

    // DNS-001 now arrives in the unified alert list as a signal; names render as literal text.
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Alerts", exact: true })
      .click();
    await page
      .getByRole("combobox", { name: "Rule", exact: true })
      .selectOption("DNS-001");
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
    await expect(facts).toContainText("corp.example.test");
    await expect(facts).toContainText("updates.vendor-lab.test");
    await expect(facts).toContainText("evilcorp.example.test");
    await expect(facts).toContainText("_script_.test");
    // Punycode stays literal; it is never decoded or interpreted.
    await expect(facts).toContainText("xn--e1afmkfd.test");
    await expect(facts).not.toContainText("api.corp.example.test");
    await expect(
      page.getByText("Investigative signals · Synthetic lab"),
    ).toBeVisible();
    expect(await facts.locator("img, script, a, iframe").count()).toBe(0);
    await accessible(page);

    // The same pair of switches turns it off again.
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Settings", exact: true })
      .click();
    await panel
      .getByRole("button", { name: "Turn DNS enrichment off", exact: true })
      .click();
    await expect(panel.getByRole("status")).toContainText("Off");
    expect((await ingest(crypto.randomUUID())).status()).toBe(409);
  } finally {
    // Leave the shared lab with the default, whatever happened above.
    const settings = await authority.client.get("/api/v1/dns/settings");
    const current = await settings.json();
    if (current.enabled)
      await authority.client.patch("/api/v1/dns/settings", {
        headers,
        data: { workspace_version: current.workspace_version, enabled: false },
      });
    await machine.dispose();
  }
});
