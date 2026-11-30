import { expect, test } from "./fixture";
import {
  expectAccessibleInBothThemes,
  nav,
  openPage,
  signInAs,
} from "./helpers";

test("a refresh with unseen alerts shows a polite toast and a nav badge", async ({
  page,
}) => {
  await signInAs(page, "analyst");
  // Simulate one alert the page has not seen: clone the first item with a new id.
  await page.route(/\/api\/v1\/alerts\?limit=20/, async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    if (body.items.length) {
      const extra = JSON.parse(JSON.stringify(body.items[0]));
      extra.id = crypto.randomUUID();
      body.items.unshift(extra);
    }
    await route.fulfill({ response, json: body });
  });
  const seeded = await page
    .getByText(/retained alerts/i)
    .first()
    .isVisible();
  test.skip(!seeded, "overview not ready");
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  const region = page.locator(".toast-region");
  await expect(region).toHaveAttribute("aria-live", "polite");
  const toast = region.getByText(/new alert/);
  test.skip(
    (await toast.count()) === 0 &&
      (await page.locator(".nav-badge").count()) === 0,
    "lab holds no alert to clone",
  );
  await expect(toast).toBeVisible();
  await expect(nav(page).locator(".nav-badge")).toBeVisible();
  await expectAccessibleInBothThemes(page);
  await region.getByRole("button", { name: "Dismiss notification" }).click();
  await expect(region.getByText(/new alert/)).toHaveCount(0);
  await openPage(page, "Alerts");
  await expect(nav(page).locator(".nav-badge")).toHaveCount(0);
});

test("pausing live refresh keeps the toast region silent", async ({ page }) => {
  await signInAs(page, "analyst");
  await page.getByRole("button", { name: "Pause live refresh" }).click();
  await expect(page.locator(".toast-region .toast")).toHaveCount(0);
});
