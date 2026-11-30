import { expect, test } from "./fixture";
import { expectAccessibleInBothThemes, openPage, signInAs } from "./helpers";

test("an empty alert list explains itself and never implies safety", async ({
  page,
}) => {
  await signInAs(page, "analyst");
  await page.route(/\/api\/v1\/alerts\?/, (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await openPage(page, "Alerts");
  const empty = page.locator(".empty-state");
  await expect(empty).toContainText("No alerts retained in this view.");
  await expect(empty).toContainText("telemetry question");
  await expect(empty).not.toContainText(/\b(safe|secure|all clear)\b/i);
  await expect(
    empty.getByRole("button", { name: "Clear alert filters" }),
  ).toBeVisible();
  await expectAccessibleInBothThemes(page);
});
