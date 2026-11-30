import { expect, test } from "./fixture";
import { expectAccessibleInBothThemes, openPage, signInAs } from "./helpers";

test("system status reports what the API exposes and marks the rest unknown", async ({
  page,
}) => {
  await signInAs(page, "viewer");
  await openPage(page, "System status");
  await expect(page.getByText("API liveness")).toBeVisible();
  await expect(page.getByText("API readiness")).toBeVisible();
  const version = page
    .locator(".status-row")
    .filter({ hasText: "Schema and migration version" });
  await expect(version).toContainText("Not reported");
  await expect(
    page
      .locator(".status-row")
      .filter({ hasText: "Detection worker last run" }),
  ).toContainText("Not reported");
  await expect(
    page.locator(".status-row").filter({ hasText: "Build and version" }),
  ).toContainText(/v\d/);
  await expectAccessibleInBothThemes(page);
});
