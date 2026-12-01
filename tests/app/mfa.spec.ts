import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { actorFor, openSignIn, test, expect, type Page } from "./fixture";

// F6: local TOTP enrollment and an MFA sign-in, keyboard only. Lab scope; synthetic accounts.
const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };

const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"; // pragma: allowlist secret -- synthetic test value
function totp(secret: string, step: number) {
  let bits = "";
  for (const character of secret.replace(/\s/g, "").toUpperCase())
    bits += ALPHABET.indexOf(character).toString(2).padStart(5, "0");
  const key = Buffer.from(
    bits.match(/.{8}/g)!.map((byte) => parseInt(byte, 2)),
  );
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  const digest = createHmac("sha1", key).update(counter).digest();
  const offset = digest[digest.length - 1]! & 0x0f;
  const value = digest.readUInt32BE(offset) & 0x7fffffff;
  return String(value % 1_000_000).padStart(6, "0");
}
const currentStep = () => Math.floor(Date.now() / 30_000);

async function accessible(page: Page) {
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}
async function pressEnter(page: Page, target: ReturnType<Page["locator"]>) {
  await target.focus();
  await expect(target).toBeFocused();
  await page.keyboard.press("Enter");
}
async function signInWithPassword(page: Page, role: "viewer") {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.keyboard.press("Enter");
}

test("a user enrolls an authenticator and signs in with a code, then a recovery code", async ({
  page,
}, info) => {
  test.skip(info.project.name === "mobile", "keyboard-only check");
  // The sign-in form advertises single sign-on without breaking accessibility.
  await openSignIn(page);
  await expect(
    page.getByRole("button", { name: "Use single sign-on", exact: true }),
  ).toBeVisible();
  await accessible(page);

  await signInWithPassword(page, "viewer");
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();

  // Enrollment, keyboard only.
  await pressEnter(page, page.getByRole("button", { name: /^Account: / }));
  await pressEnter(
    page,
    page.getByRole("button", { name: "Account security", exact: true }),
  );
  await expect(
    page.getByRole("heading", { name: "Account security", exact: true }),
  ).toBeVisible();
  const panel = page.getByRole("region", {
    name: "Multi-factor authentication",
    exact: true,
  });
  await expect(panel.getByText("Add an authenticator app")).toBeVisible();
  await accessible(page);
  await pressEnter(
    page,
    panel.getByRole("button", { name: "Set up authenticator app" }),
  );
  await expect(panel.getByRole("img", { name: /QR code/ })).toBeVisible();
  const secret = (await panel.getByLabel("Setup key").textContent())!.trim();
  expect(secret.replace(/\s/g, "")).toMatch(/^[A-Z2-7]{32}$/);
  await accessible(page);
  // A wrong code is refused with an explanation, and nothing is enrolled.
  const code = panel.getByLabel("Six-digit code from the app");
  await code.focus();
  await page.keyboard.type("12345");
  await page.keyboard.press("Enter");
  await expect(panel.getByRole("alert")).toContainText("six digits");
  await code.fill("");
  await code.focus();
  await page.keyboard.type(totp(secret, currentStep()));
  await page.keyboard.press("Enter");
  const codesHeading = panel.getByRole("heading", {
    name: "Save your recovery codes",
    exact: true,
  });
  await expect(codesHeading).toBeVisible();
  await expect(codesHeading).toBeFocused();
  const recovery = await panel.locator(".mfa-codes code").allTextContents();
  expect(recovery).toHaveLength(10);
  for (const item of recovery)
    expect(item).toMatch(/^[A-Z2-9]{5}-[A-Z2-9]{5}$/);
  await accessible(page);
  await pressEnter(
    page,
    panel.getByRole("button", { name: "I have saved these codes" }),
  );
  await expect(panel.getByText("Recovery codes remaining")).toBeVisible();
  await expect(panel.getByText("10", { exact: true })).toBeVisible();

  // Sign out, then sign in again: the password alone no longer opens a session.
  await pressEnter(page, page.getByRole("button", { name: "Sign out" }));
  await signInWithPassword(page, "viewer");
  const challenge = page.getByRole("heading", {
    name: "Enter your authentication code",
    exact: true,
  });
  await expect(challenge).toBeVisible();
  await expect(challenge).toBeFocused();
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toHaveCount(0);
  await accessible(page);
  const entry = page.getByLabel("Authentication code", { exact: true });
  await page.keyboard.press("Tab");
  await expect(entry).toBeFocused();
  await page.keyboard.type("000000");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("not accepted");
  await entry.fill("");
  await entry.focus();
  // The enrollment code is spent; the next step is inside the accepted window.
  await page.keyboard.type(totp(secret, currentStep() + 1));
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();

  // A recovery code signs in once.
  await pressEnter(page, page.getByRole("button", { name: "Sign out" }));
  await signInWithPassword(page, "viewer");
  await expect(challenge).toBeVisible();
  await page.getByLabel("Authentication code", { exact: true }).focus();
  await page.keyboard.type(recovery[0]!);
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await pressEnter(page, page.getByRole("button", { name: /^Account: / }));
  await pressEnter(
    page,
    page.getByRole("button", { name: "Account security", exact: true }),
  );
  await expect(panel.getByText("9", { exact: true })).toBeVisible();
  await accessible(page);
});
