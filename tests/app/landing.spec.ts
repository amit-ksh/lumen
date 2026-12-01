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
async function axe(page: Page) {
  const report = await new AxeBuilder({ page }).analyze();
  expect(
    report.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
}

test("the hero fits the first screen and sign-in opens as a dialog", async ({
  page,
}, info) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(
    page.getByRole("heading", { level: 1, name: /Every device, seen\./ }),
  ).toBeVisible();
  // First visit: the landing, not a sign-in form.
  await expect(page.getByLabel("Workspace", { exact: true })).toBeHidden();
  if (info.project.name === "desktop") {
    const bottom = await page.evaluate(
      () => document.querySelector(".lp-hero")!.getBoundingClientRect().bottom,
    );
    expect(bottom).toBeLessThanOrEqual(page.viewportSize()!.height + 1);
  }
  await page
    .getByRole("button", { name: "Open the live lab", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Workspace access" });
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await expect(dialog.getByLabel("Workspace", { exact: true })).toBeFocused();
  await expect(dialog.getByLabel("Username", { exact: true })).toBeVisible();
  await expect(dialog.getByLabel("Password", { exact: true })).toBeVisible();
  await expect(
    dialog.getByText("Do not enter patient data, PHI or production captures."),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  // Section links open it too.
  await page.getByRole("link", { name: "Try it in the lab" }).click();
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await expect(dialog).toBeHidden();
});

test("landing states the product boundaries in plain words", async ({
  page,
}) => {
  await page.goto("/");
  for (const name of [
    "Medical devices can't run security software.",
    "Why teams choose Lumen",
    "From mirror port to decision, in four steps",
    "Proven on a real QNX 8.0 workload",
    "Designed to do less, on purpose",
  ])
    await expect(page.getByRole("heading", { name })).toBeVisible();
  for (const text of [
    "No agents on devices",
    "No payload, ever",
    "No blocking or remote control",
    "No clinical decisions",
    "Silence reported as a gap",
  ])
    await expect(page.getByText(text, { exact: true })).toBeVisible();
  await expect(
    page.getByRole("contentinfo").getByRole("link", {
      name: "Security and boundaries",
    }),
  ).toBeVisible();
});

test("landing is accessible without horizontal scroll at 320px and 200% zoom", async ({
  page,
}) => {
  await page.goto("/");
  await settle(page);
  await axe(page);
  await openSignIn(page);
  await settle(page);
  await axe(page);
  await page.keyboard.press("Escape");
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

test("under reduced motion the landing does not move", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await settle(page);
  const moving = await page.evaluate(() =>
    [...document.querySelectorAll(".lp-hero-copy > *, .lp-float, .lp-video")]
      .map((el) => {
        const style = getComputedStyle(el);
        return style.translate + "|" + style.filter + "|" + style.animationName;
      })
      .filter((value) => !/^none\|none\|(none|lp-fade)$/.test(value)),
  );
  expect(moving).toEqual([]);
});
