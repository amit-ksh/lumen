import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { openSignIn, expect, test, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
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
}

// WT-001: Tab cycles inside a modal dialog, a typed draft survives, and
// Escape closes the dialog and returns focus to the control that opened it.
test("dialog traps Tab, keeps the draft and restores focus on Escape", async ({
  page,
}) => {
  await signIn(page, "analyst");
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Incidents", exact: true })
    .click();
  const opener = page.getByRole("button", {
    name: "Create manual investigation",
  });
  await opener.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const title = dialog.getByLabel("Investigation title");
  await title.fill("Keyboard draft kept");
  for (let step = 0; step < 12; step += 1) {
    await page.keyboard.press("Tab");
    expect(
      await page.evaluate(() =>
        document.activeElement?.closest("dialog") ? "inside" : "outside",
      ),
    ).toBe("inside");
  }
  for (let step = 0; step < 12; step += 1) {
    await page.keyboard.press("Shift+Tab");
    expect(
      await page.evaluate(() =>
        document.activeElement?.closest("dialog") ? "inside" : "outside",
      ),
    ).toBe("inside");
  }
  await expect(dialog).toBeVisible();
  await expect(title).toHaveValue("Keyboard draft kept");
  const report = await new AxeBuilder({ page }).analyze();
  expect(report.violations.map((v) => v.id)).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(opener).toBeFocused();
});

// WT-002: at phone width the nav strip and wide tables say that more is off screen.
test("tables and navigation show a scroll cue at phone width", async ({
  page,
}, info) => {
  test.skip(info.project.name !== "mobile", "phone layout only");
  await signIn(page, "admin");
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name: "Devices", exact: true })
    .click();
  await expect(page.locator(".table-scroll").first()).toBeVisible();
  const cue = await page.evaluate(() => {
    const table = document.querySelector(".table-scroll");
    const nav = document.querySelector(".sidebar nav");
    return {
      table: getComputedStyle(table!, "::before").content,
      nav: getComputedStyle(nav!, "::after").content,
    };
  });
  expect(cue.table).toContain("Swipe sideways");
  expect(cue.nav).toContain("›");
});
