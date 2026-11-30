import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixture";

test("public security page states boundaries and is reachable from the landing page", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByRole("contentinfo")
    .getByRole("link", { name: "Security and boundaries" })
    .click();
  await expect(
    page.getByRole("heading", { level: 1, name: /what lumen is/i }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "What Lumen does not do" }),
  ).toBeVisible();
  await expect(page.getByText("Does not read packet payloads.")).toBeVisible();
  await expect(page.getByText(/not certified/i).first()).toBeVisible();
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    const report = await new AxeBuilder({ page }).analyze();
    expect(
      report.violations.map((v) => v.id),
      colorScheme,
    ).toEqual([]);
  }
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
});
