import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { openSignIn, expect, test, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };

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
  await expect(page.locator(".overview-stats")).toBeVisible();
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

test("shell keeps navigation names and is accessible for admin", async ({
  page,
}) => {
  await signIn(page, "admin");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await expect(nav.getByRole("button")).toHaveText([
    "Overview",
    "Devices",
    "Sensors",
    "Capture segments",
    "Topology",
    "Alerts",
    "Incidents",
    "Baselines",
    "Network events",
    "Users",
    "Audit",
    "Settings",
    "System status",
  ]);
  await expect(nav.getByRole("button", { name: "Overview" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  // Session and account actions live in the account menu behind the avatar.
  await page.getByRole("button", { name: /^Account: / }).click();
  await expect(
    page.getByRole("button", { name: "Verify session again" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await assertAccessible(page);
  await nav.getByRole("button", { name: "Devices", exact: true }).click();
  await expect(
    nav.getByRole("button", { name: "Devices", exact: true }),
  ).toHaveAttribute("aria-current", "page");
  await assertAccessible(page);
});

test("viewer navigation hides events and general group", async ({ page }) => {
  await signIn(page, "viewer");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await expect(nav.getByRole("button", { name: "Network events" })).toHaveCount(
    0,
  );
  await expect(nav.getByRole("button", { name: "Users" })).toHaveCount(0);
});

test("skip link moves focus to main content", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "keyboard-only check");
  await signIn(page, "admin");
  const skip = page.getByRole("link", { name: "Skip to main content" });
  await skip.focus();
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
});

test("Go to page dialog filters destinations, closes on Escape and returns focus", async ({
  page,
}, info) => {
  test.skip(info.project.name === "mobile", "keyboard-only check");
  await signIn(page, "viewer");
  const trigger = page.getByRole("button", { name: /^Go to page/ });
  await trigger.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Go to page" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel("Filter pages")).toBeFocused();
  await assertAccessible(page);
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Control+k");
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Filter pages").fill("capture");
  await expect(dialog.getByRole("button")).toHaveText(["Capture segments"]);
  await page.keyboard.press("Enter");
  await expect(dialog).not.toBeVisible();
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Capture segments", exact: true }),
  ).toHaveAttribute("aria-current", "page");
});

test("mobile navigation stays visible and follows the dark color scheme", async ({
  page,
}, info) => {
  test.skip(info.project.name !== "mobile", "mobile layout check");
  await page.emulateMedia({ colorScheme: "dark" });
  await signIn(page, "admin");
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button", { name: "Overview", exact: true }),
  ).toBeVisible();
  const background = await page.evaluate(
    () =>
      getComputedStyle(document.querySelector(".workspace")!).backgroundColor,
  );
  // Lumen identity (ADR-0064): with no stored choice the theme follows the OS (--color-bg-frame).
  expect(background).toBe("rgb(13, 21, 38)");
  await assertAccessible(page);
});
