import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { actorFor, openSignIn, test, expect, type Page } from "./fixture";

// F11: synthetic CMMS/NAC/LLDP file imports. Local lab only; external gate open.
const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";

async function signIn(page: Page, role: "admin" | "analyst" | "viewer") {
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
const unique = () => crypto.randomUUID().replaceAll("-", "").slice(0, 10);
const nav = (page: Page, name: string) =>
  page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true });
const file = (name: string, text: string) => ({
  name,
  mimeType: name.endsWith(".json") ? "application/json" : "text/csv",
  buffer: Buffer.from(text),
});

for (const role of ["viewer", "analyst"] as const)
  test(`${role}s cannot reach imports`, async ({ page }) => {
    await signIn(page, role);
    for (const path of ["/api/v1/imports"])
      expect((await page.request.get(path)).status(), path).toBe(403);
    if (role === "viewer")
      expect(
        (await page.request.get("/api/v1/binding-suggestions")).status(),
      ).toBe(403);
    await expect(nav(page, "Settings")).toHaveCount(0);
  });

test("an administrator imports a file through the wizard; NAC rows stay suggestions until approved", async ({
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
    slug: "imp-" + id,
    name: "Fictional import segment " + id,
    capture_scope: "Synthetic import fixture segment only, no live capture",
  });
  const tag = "IMP-" + id.toUpperCase();
  const device = await post("/api/v1/devices", {
    asset_tag: tag,
    name: "Fictional import device " + id,
    profile: "other",
  });
  const octets = [
    1 + Math.floor(Math.random() * 250),
    1 + Math.floor(Math.random() * 250),
  ];
  const address = `198.19.${octets[0]}.${octets[1]}`;
  await post("/api/v1/device-mappings", {
    device_id: device.id,
    capture_segment_id: segment.id,
    address,
    identity_confidence: "high",
    rationale: "Fictional isolated import lab mapping",
  });
  const mac = "02:00:5e:" + id.slice(0, 6).replace(/(..)(..)(..)/, "$1:$2:$3");

  await signIn(page, "admin");
  await nav(page, "Settings").click();
  const panel = page.getByRole("region", {
    name: "Asset, NAC and LLDP imports (synthetic files)",
  });
  await expect(panel).toBeVisible();
  await expect(panel).toContainText("Local lab only; external gate open.");
  await expect(
    panel.getByRole("listitem").filter({ hasText: "1. Choose a file" }),
  ).toHaveAttribute("aria-current", "step");
  const chooser = panel.getByLabel("Synthetic file (.csv or .json)");

  // A file with a person column is refused as a whole, with a stated reason.
  await chooser.setInputFiles(
    file(
      "bad.csv",
      `asset_tag,model,location_label,patient_name\n${tag},m,l,x\n`,
    ),
  );
  await panel.getByRole("button", { name: "Check file (dry run)" }).click();
  await expect(panel.getByRole("alert")).toContainText("Nothing was stored");

  // Formula-looking values are accepted as data and shown literally.
  const model = "=1+" + id;
  const location = "@SUM(" + id + ")";
  await chooser.setInputFiles(
    file(
      "assets.csv",
      `asset_tag,model,location_label\n${tag},${model},${location}\n`,
    ),
  );
  await panel.getByRole("button", { name: "Check file (dry run)" }).click();
  const rows = panel.getByRole("list", { name: "Rows in this file" });
  await expect(rows).toBeVisible();
  await expect(rows).toContainText("New");
  await expect(rows).toContainText(model);
  await expect(rows).toContainText(location);
  expect(await rows.locator("img, script, a, iframe").count()).toBe(0);
  await expect(
    panel.getByRole("listitem").filter({ hasText: "2. Review the diff" }),
  ).toHaveAttribute("aria-current", "step");
  await accessible(page);
  // Nothing is stored until the apply.
  const before = await authority.client.get(
    `/api/v1/devices/${device.id}/external-attributes`,
  );
  expect((await before.json()).items).toHaveLength(0);
  await panel.getByRole("button", { name: "Apply import" }).click();
  await expect(panel.getByRole("status").last()).toContainText(
    "Import applied",
  );
  await expect(
    panel.getByRole("listitem").filter({ hasText: "3. Applied" }),
  ).toHaveAttribute("aria-current", "step");

  // The same file again is recognized, not re-applied.
  await panel.getByRole("button", { name: "Import another file" }).click();
  await panel
    .getByLabel("Synthetic file (.csv or .json)")
    .setInputFiles(
      file(
        "assets.csv",
        `asset_tag,model,location_label\n${tag},${model},${location}\n`,
      ),
    );
  await panel.getByRole("button", { name: "Check file (dry run)" }).click();
  await expect(panel).toContainText("already applied");
  await expect(panel.getByRole("button", { name: "Apply import" })).toHaveCount(
    0,
  );

  // NAC: a suggestion appears, and no binding exists until the administrator approves it.
  await panel.getByRole("button", { name: "Import another file" }).click();
  await panel.getByLabel("File type").selectOption("nac_endpoints");
  await panel
    .getByLabel("Synthetic file (.csv or .json)")
    .setInputFiles(
      file(
        "nac.csv",
        `mac,ip,segment,posture\n${mac},${address},imp-${id},compliant\n`,
      ),
    );
  await panel.getByRole("button", { name: "Check file (dry run)" }).click();
  await expect(rows).toContainText("Suggestion will be created");
  await panel.getByRole("button", { name: "Apply import" }).click();
  await expect(panel.getByRole("status").last()).toContainText(
    "Import applied",
  );
  await expect(panel).toContainText(mac);
  const bindings = await authority.client.get(
    `/api/v1/device-bindings?device_id=${device.id}`,
  );
  expect((await bindings.json()).items).toHaveLength(0);
  await accessible(page);
  await panel
    .getByRole("button", { name: `Approve suggestion for ${mac}` })
    .click();
  await panel
    .getByLabel(/Rationale for approval/)
    .fill("Confirmed in the synthetic lab sheet");
  await panel.getByRole("button", { name: "Confirm approval" }).click();
  await expect(
    panel.getByRole("button", { name: `Approve suggestion for ${mac}` }),
  ).toHaveCount(0);
  const approved = await authority.client.get(
    `/api/v1/device-bindings?device_id=${device.id}`,
  );
  expect((await approved.json()).items).toHaveLength(1);

  // Imported attributes show on the device page, as text, with source and confidence.
  await nav(page, "Devices").click();
  await page
    .getByText("Fictional import device " + id)
    .first()
    .click();
  const attributes = page.getByRole("region", { name: "Imported attributes" });
  await expect(attributes).toBeVisible();
  await expect(attributes).toContainText(model);
  await expect(attributes).toContainText(location);
  await expect(attributes).toContainText("Source CMMS");
  await expect(attributes).toContainText("Source NAC");
  await expect(attributes).toContainText("Local lab only; external gate open.");
  expect(await attributes.locator("img, script, a, iframe").count()).toBe(0);
  await accessible(page);
});
