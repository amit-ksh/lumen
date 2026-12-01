import { expect, test } from "./fixture";
import { expectAccessibleInBothThemes, nav, signInAs } from "./helpers";

test("question mark opens shortcuts and g sequences navigate", async ({
  page,
}, info) => {
  test.skip(info.project.name === "mobile", "keyboard-only check");
  await signInAs(page, "analyst");
  await page.keyboard.press("?");
  const dialog = page.getByRole("dialog", { name: "Keyboard shortcuts" });
  await expect(dialog).toBeVisible();
  await expectAccessibleInBothThemes(page);
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  for (const [keys, heading] of [
    ["gt", "Topology"],
    ["ga", "Alerts"],
    ["gi", "Incidents"],
    ["go", "Overview"],
  ] as const) {
    await page.keyboard.press(keys[0]!);
    await page.keyboard.press(keys[1]!);
    await expect(
      page.getByRole("heading", { name: heading, exact: true }),
    ).toBeVisible();
  }
});

test("shortcuts never fire inside a text field", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "keyboard-only check");
  await signInAs(page, "analyst");
  await page.keyboard.press("Control+k");
  const filter = page.getByLabel("Filter pages");
  await filter.fill("");
  await page.keyboard.type("?gt");
  await expect(filter).toHaveValue("?gt");
  await expect(
    page.getByRole("dialog", { name: "Keyboard shortcuts" }),
  ).toHaveCount(0);
});

test("the tour is replayable from help, traps focus, closes on Escape", async ({
  page,
}, info) => {
  test.skip(info.project.name === "mobile", "keyboard-only check");
  await signInAs(page, "viewer");
  await page
    .getByRole("button", { name: "Help and keyboard shortcuts" })
    .click();
  await page.getByRole("button", { name: "Replay the tour" }).click();
  const tour = page.getByRole("dialog", { name: "Overview" });
  await expect(tour).toBeVisible();
  await expect(tour.getByText("Step 1 of 5")).toBeVisible();
  await tour.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("dialog", { name: "Alerts" })).toBeVisible();
  for (let i = 0; i < 8; i++) await page.keyboard.press("Tab");
  expect(
    await page.evaluate(() => !!document.activeElement?.closest("dialog")),
  ).toBe(true);
  await expectAccessibleInBothThemes(page);
  await page.keyboard.press("Escape");
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  expect(
    await page.evaluate(() => localStorage.getItem("lumen-tour-done")),
  ).toBe("1");
});

test("sidebar footer fits without scrolling at 1440x900", async ({
  page,
}, info) => {
  test.skip(info.project.name === "mobile", "desktop layout check");
  await page.setViewportSize({ width: 1440, height: 900 });
  await signInAs(page, "admin");
  const fits = await page.evaluate(() => {
    const side = document.querySelector(".sidebar")!;
    return side.scrollHeight <= side.clientHeight + 1;
  });
  expect(fits).toBe(true);
  await expect(
    page.getByRole("link", { name: /Design preview/ }),
  ).toBeVisible();
  await expect(nav(page)).toBeVisible();
});
