import AxeBuilder from "@axe-core/playwright";
import { openSignIn, expect, test, type Page } from "./fixture";

async function settle(page: Page) {
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
}

test("landing keeps the sign-in card and states the boundaries honestly", async ({
  page,
}) => {
  await openSignIn(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await expect(page.getByLabel("Workspace", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Username", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Password", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign in", exact: true }),
  ).toHaveCount(1);
  await expect(
    page.getByRole("navigation", { name: "Landing sections" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "How it works" }),
  ).toBeVisible();
  const boundaries = page.getByRole("heading", {
    name: "Boundaries and limitations",
  });
  await expect(boundaries).toBeVisible();
  for (const text of [
    "No agent, no image changes",
    "Metadata only",
    "Silence is a gap",
    "No device control",
    "No clinical use",
  ]) {
    await expect(page.getByRole("heading", { name: text })).toBeVisible();
  }
  await expect(
    page.getByText("Do not enter patient data, PHI or production captures."),
  ).toBeVisible();
  // The preview is labelled synthetic and exposes no form fields.
  await expect(
    page.getByText(
      "Illustrative synthetic preview. Not live data, not your workspace.",
    ),
  ).toBeVisible();
  const preview = page.locator(".pv");
  await expect(preview).toHaveAttribute("aria-hidden", "true");
  await expect(preview.locator("label, input, button, a")).toHaveCount(0);
});

test("landing is accessible without horizontal scroll at 320px and 200% zoom", async ({
  page,
}) => {
  await openSignIn(page);
  await settle(page);
  const report = await new AxeBuilder({ page }).analyze();
  expect(
    report.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
  await page.setViewportSize({ width: 320, height: 700 });
  await settle(page);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(320);
  // 200% zoom of a 1280px window is a 640 CSS px layout.
  await page.setViewportSize({ width: 640, height: 450 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(640);
});

test("preview pause control toggles and the preview starts paused under reduced motion", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await openSignIn(page);
  const toggle = page.getByRole("button", { name: "Pause preview" });
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  // No movement, scale or blur under reduce.
  const styles = await page.evaluate(() =>
    [...document.querySelectorAll(".hero-word, .step-card, .pv-bar")].map(
      (el) => {
        const style = getComputedStyle(el);
        return style.translate + "|" + style.filter;
      },
    ),
  );
  expect(styles.every((value) => value === "none|none")).toBe(true);
});
