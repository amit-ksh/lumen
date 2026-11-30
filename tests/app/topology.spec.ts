import { expect, test } from "./fixture";
import { expectAccessibleInBothThemes, openPage, signInAs } from "./helpers";

test("topology shows sensors, segments and devices with a keyboard list", async ({
  page,
}) => {
  await signInAs(page, "analyst");
  await openPage(page, "Topology");
  await expect(page.getByRole("region", { name: "Legend" })).toContainText(
    "Telemetry gap",
  );
  await expect(page.getByRole("button", { name: "Map" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expectAccessibleInBothThemes(page);
  await page.getByRole("button", { name: "List", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: /^Capture segments/ }),
  ).toBeVisible();
  await expectAccessibleInBothThemes(page);
});

test("a topology node opens the existing device detail", async ({ page }) => {
  await signInAs(page, "analyst");
  await openPage(page, "Topology");
  await page.getByRole("button", { name: "List", exact: true }).click();
  const device = page
    .locator(".topo-group")
    .filter({ hasText: "Devices" })
    .getByRole("button")
    .first();
  test.skip((await device.count()) === 0, "no devices in this lab");
  await device.click();
  await expect(
    page.getByRole("button", { name: /back/i }).first(),
  ).toBeVisible();
});

test("viewer reaches topology and unavailable sections are labelled", async ({
  page,
}) => {
  await signInAs(page, "viewer");
  await openPage(page, "Topology");
  await expect(page.locator(".topo-stage, .empty-state").first()).toBeVisible();
  await expectAccessibleInBothThemes(page);
});
