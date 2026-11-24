import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { openSignIn, test, expect, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";
// A synthetic P-256 certificate request; its key was discarded when it was generated.
const CSR = `-----BEGIN CERTIFICATE REQUEST-----
MIHSMHkCAQAwFzEVMBMGA1UEAwwMYnJvd3Nlci1zcGVjMFkwEwYHKoZIzj0CAQYI
KoZIzj0DAQcDQgAE+O8BN2/8+4GNZcXFe2ZkS4n5WsozY2ZMucPE4DJBAHhekbYW
XYuFOUBWDrxuPfXLTgW8icKive7uPTvqnvOSoKAAMAoGCCqGSM49BAMCA0kAMEYC
IQD4Zp3LGSNU7OtgJi8E7xAQ7soZcgmB2hvcmV6758P+igIhAOhoEPazEiMgXWNs
0Z1uX5OxXDv1oUVo3jrIUbeqR9rY
-----END CERTIFICATE REQUEST-----`;

async function read(page: Page, path: string) {
  const response = await page.request.get(path);
  expect(response.status()).toBe(200);
  return response.json();
}
async function accessible(page: Page) {
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map((item) => ({
      id: item.id,
      targets: item.nodes.map((node) => node.target),
    })),
  ).toEqual([]);
}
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
async function openSensors(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Sensors", exact: true })
    .click();
}

test("an administrator issues and revokes a sensor certificate; the page is accessible", async ({
  page,
}) => {
  await signIn(page, "admin");
  const identity = await read(page, "/api/v1/auth/me");
  const segment = (await read(page, "/api/v1/capture-segments?limit=100"))
    .items[0].id as string;
  const slug = "cert-sensor-" + crypto.randomUUID().slice(0, 8);
  const created = await page.request.post("/api/v1/sensors", {
    headers: { Origin: origin, "X-CSRF-Token": identity.csrf_token as string },
    data: {
      slug,
      name: "Fictional certificate sensor",
      capture_segment_id: segment,
      capture_mode: "fixture",
    },
  });
  expect(created.status()).toBe(201);

  await openSensors(page);
  for (let n = 0; n < 12; n++) {
    await expect(
      page.getByRole("navigation", {
        name: "Registered sensor pages",
        exact: true,
      }),
    ).toBeVisible();
    if (
      await page
        .getByRole("button", { name: "Review sensor " + slug, exact: true })
        .count()
    )
      break;
    await page
      .getByRole("navigation", { name: "Registered sensor pages", exact: true })
      .getByRole("button", { name: "Next page", exact: true })
      .click();
  }
  await page
    .getByRole("button", { name: "Review sensor " + slug, exact: true })
    .click();
  const panel = page.getByRole("region", {
    name: "Sensor certificates",
    exact: true,
  });
  await expect(panel).toBeVisible();
  await expect(
    panel.getByText("No certificates have been issued"),
  ).toBeVisible();
  await accessible(page);

  await panel.getByLabel("Certificate signing request (PEM)").fill(CSR);
  await panel
    .getByRole("button", { name: "Issue certificate", exact: true })
    .click();
  await expect(panel.getByText("Certificate issued.")).toBeVisible();
  await expect(panel.getByLabel("Certificate (PEM)")).toHaveValue(
    /BEGIN CERTIFICATE/,
  );
  await expect(
    panel.getByRole("cell", { name: "Valid", exact: true }),
  ).toBeVisible();
  await expect(
    panel.getByRole("cell", { name: "ec-p256", exact: true }),
  ).toBeVisible();
  await accessible(page);

  await panel.getByRole("button", { name: /^Revoke certificate/ }).click();
  await panel
    .getByLabel("Reason for revoking (10 to 500 characters)")
    .fill("Synthetic browser spec revocation");
  await panel.getByRole("button", { name: /^Confirm revoke/ }).click();
  await expect(panel.getByText("Certificate revoked.")).toBeVisible();
  await expect(
    panel.getByRole("cell", { name: "Revoked", exact: true }),
  ).toBeVisible();
  await expect(
    panel.getByRole("button", { name: /^Revoke certificate/ }),
  ).toHaveCount(0);
  await accessible(page);
});

test("non-administrators never see the certificate panel", async ({ page }) => {
  await signIn(page, "analyst");
  await openSensors(page);
  await page
    .getByRole("button", { name: /^Review sensor/ })
    .first()
    .click();
  await expect(
    page.getByRole("region", { name: "Sensor registration details" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Sensor certificates" }),
  ).toHaveCount(0);
});
