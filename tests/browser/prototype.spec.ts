import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("light prototype supports evidence, safe notes, filters and uncertainty states", async ({
  page,
}) => {
  await page.goto("/prototype.html");
  await expect(
    page.getByRole("heading", { name: "Your monitoring workspace" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Unapproved peer observed" }).click();
  await expect(page.getByRole("dialog")).toContainText(
    "Evidence confidence: High",
  );
  await expect(page.getByRole("dialog")).toContainText("Identity: High");
  await expect(page.getByRole("dialog")).toContainText("EVT-001");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page
    .getByRole("searchbox", { name: "Search overview signals" })
    .fill("no-matching-fixture");
  await expect(
    page.getByRole("heading", { name: "No signals match this view" }),
  ).toBeVisible();
  await page.getByLabel("Preview state").selectOption("stale");
  await expect(
    page.getByRole("heading", { name: "Sensor heartbeat overdue" }),
  ).toBeVisible();
  await page.getByLabel("Preview state").selectOption("error");
  await page.getByRole("button", { name: "Retry preview" }).click();
  await expect(page.getByLabel("Preview state")).toHaveValue("normal");
  await page.getByRole("button", { name: "Incidents", exact: true }).click();
  const hold = page.getByRole("region", {
    name: "Investigation retention hold preview",
  });
  const retirement = page.getByRole("region", {
    name: "Investigation retirement preview",
  });
  await expect(
    retirement.getByText("Protected by an active hold", { exact: true }),
  ).toBeVisible();
  await expect(retirement.locator("svg")).toHaveCSS("width", "36px");
  await expect(hold.getByText("Hold active", { exact: true })).toBeVisible();
  await expect(
    hold.getByRole("button", { name: "Review release hold", exact: true }),
  ).toBeDisabled();
  await expect(hold.locator("svg").first()).toHaveCSS("width", "36px");
  expect(
    (await new AxeBuilder({ page }).include("#view-incidents").analyze())
      .violations,
  ).toEqual([]);
  await page
    .getByLabel("Investigation note / resolution reason")
    .fill("<img src=x onerror=alert(1)> Reviewed fictional evidence.");
  await page.getByLabel("Human investigation status").selectOption("resolved");
  await page
    .getByRole("button", { name: "Save note and status in prototype" })
    .click();
  await expect(page.locator("#timeline")).toContainText(
    "<img src=x onerror=alert(1)>",
  );
  await expect(page.locator("#timeline img")).toHaveCount(0);
  await page.getByLabel("Preview state").selectOption("viewer");
  await expect(
    page.getByRole("button", { name: "Save note and status in prototype" }),
  ).toBeDisabled();
});

test("baseline history, accessibility and responsive light layout", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.goto("/prototype.html");
  await expect(page.locator("html")).toHaveCSS("color-scheme", "light");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  const audit = await new AxeBuilder({ page }).analyze();
  expect(audit.violations).toEqual([]);
  await page.getByRole("button", { name: "Baselines", exact: true }).click();
  const volume = page.getByLabel("Recorded connection byte limit (optional)", {
    exact: true,
  });
  await page
    .getByLabel(
      "Admin preview · rationale to approve observed peer 203.0.113.84",
    )
    .fill("Verified fictional peer owner for future lab traffic.");
  for (const invalid of ["10000000000000000000", "9223372036854775808"]) {
    await volume.fill(invalid);
    await expect(volume).toHaveValue(invalid);
    await page
      .getByRole("button", { name: "Publish prototype baseline revision" })
      .click();
    expect(
      await volume.evaluate(
        (element: HTMLInputElement) => element.validity.valid,
      ),
    ).toBe(false);
    await expect(page.locator("#baseline-version")).toHaveText("Version 3");
  }
  await volume.fill("9007199254740993");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page
    .getByLabel(
      "Admin preview · rationale to approve observed peer 203.0.113.84",
    )
    .fill("Verified fictional peer owner for future lab traffic.");
  await page
    .getByRole("button", { name: "Publish prototype baseline revision" })
    .click();
  await expect(page.locator("#baseline-version")).toContainText("Version 4");
  await expect(page.locator("#prototype-volume")).toHaveText(
    "9007199254740993 bytes",
  );
  await page
    .getByRole("button", { name: "Alerts", exact: false })
    .first()
    .click();
  await page.getByRole("button", { name: "Unapproved peer observed" }).click();
  await expect(page.getByRole("dialog")).toContainText("v3 · BL-PM-003");
  await page.getByRole("button", { name: "Close evidence" }).click();
});

test("navigation and retention previews remain accessible and responsive", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.goto("/prototype.html");
  for (const name of ["Devices", "Sensors", "Audit", "Settings", "Overview"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.locator("#page-title")).toBeFocused();
    if (name === "Settings") {
      for (const title of [
        "Browser session retention",
        "Revoked sensor proof retention",
        "Heartbeat diagnostic retention",
        "Closed investigation retention",
      ]) {
        const retention = page.getByRole("region", {
          name: title + " preview",
        });
        await expect(
          retention.getByRole("heading", { name: title }),
        ).toBeVisible();
        await expect(
          retention.getByText("Disabled", { exact: true }),
        ).toBeVisible();
        await expect(retention.locator("svg")).toHaveCSS("width", "40px");
      }
      expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBeTruthy();
    }
  }
});

test("volume evidence preview preserves original facts and the viewer boundary", async ({
  page,
}) => {
  await page.goto("/prototype.html");
  await page
    .getByRole("button", { name: "Alerts", exact: false })
    .first()
    .click();
  const title = "Recorded connection volume exceeded approved limit";
  await page.getByRole("button", { name: title, exact: false }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("501 bytes", { exact: true })).toBeVisible();
  await expect(dialog.getByText("200 bytes", { exact: true })).toBeVisible();
  await expect(dialog.getByText("301 bytes", { exact: true })).toBeVisible();
  await expect(dialog.getByText("500 bytes", { exact: true })).toBeVisible();
  await expect(dialog).toContainText("v3 · BL-PM-003");
  expect(
    (await new AxeBuilder({ page }).include("#evidence-dialog").analyze())
      .violations,
  ).toEqual([]);
  await page
    .getByRole("button", { name: "Close evidence", exact: true })
    .click();
  await page.getByLabel("Preview state").selectOption("viewer");
  await page.getByRole("button", { name: title, exact: false }).click();
  await expect(dialog).toContainText(
    "available to analysts and administrators",
  );
  await expect(dialog.getByText("501 bytes", { exact: true })).toHaveCount(0);
  await expect(
    dialog.getByText("Origin recorded bytes", { exact: true }),
  ).toHaveCount(0);
});
