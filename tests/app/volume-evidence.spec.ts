import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import {
  test,
  expect,
  actorFor,
  openSignIn,
  settleAnimations,
  type Page,
} from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as {
  workspace: string;
  volume_scenarios: boolean;
};
test.skip(
  !accounts.volume_scenarios,
  "Use the isolated --volume-scenarios lab.",
);
const title = "Recorded connection volume exceeded approved limit";

async function signin(page: Page, role: "admin" | "analyst" | "viewer") {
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
async function navigate(page: Page, name: string) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();
}
async function filter(page: Page, name: "Alerts" | "Incidents") {
  await navigate(page, name);
  await page
    .getByRole("combobox", { name: "Rule", exact: true })
    .selectOption("NET-004");
  await page
    .getByRole("button", {
      name: "Apply " + name.toLowerCase() + " filters",
      exact: true,
    })
    .click();
  const result = await page.request.get(
    "/api/v1/" + name.toLowerCase() + "?rule_id=NET-004",
  );
  expect(result.status()).toBe(200);
  expect((await result.json()).items).toHaveLength(1);
  await expect(
    page
      .getByRole("region", {
        name:
          name === "Alerts" ? "Alert records" : "Human investigation records",
        exact: true,
      })
      .locator("tbody tr"),
  ).toHaveCount(1);
}
async function open(page: Page) {
  await filter(page, "Alerts");
  const table = page.getByRole("region", {
    name: "Alert records",
    exact: true,
  });
  await expect(table.getByText(title, { exact: true })).toBeVisible();
  await table.getByRole("button", { name: /Review alert/ }).click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
}
async function accessible(page: Page) {
  await settleAnimations(page);
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map((v) => v.id),
  ).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}

for (const role of ["admin", "analyst", "viewer"] as const) {
  test(
    role + " reviews original volume with the approved counter boundary",
    async ({ page }, info) => {
      await signin(page, role);
      await open(page);
      if (role === "admin") {
        const alerts = await page.request.get("/api/v1/alerts?rule_id=NET-004");
        const selected = (await alerts.json()).items[0];
        const matches = await page.request.get(
          "/api/v1/alerts/" + selected.id + "/evidence?kind=network",
        );
        const event = (await matches.json()).items[0].event;
        const base = "/api/v1/devices/" + event.device_id + "/baseline";
        const query = "?capture_segment_id=" + event.capture_segment_id;
        const current = await page.request.get(base + query);
        const approved = await current.json();
        const authority = await page.request.get("/api/v1/auth/me");
        const renewed = await page.request.post(base + "/revisions" + query, {
          headers: {
            Origin: "http://127.0.0.1:3100",
            "X-CSRF-Token": (await authority.json()).csrf_token,
          },
          data: {
            expected_version: approved.published_version,
            peers: approved.selected.peers.map(
              ({ id, ...policy }: { id: string }) => policy,
            ),
            services: approved.selected.services.map(
              ({ id, ...policy }: { id: string }) => policy,
            ),
            connection_byte_limit: "1000000",
            rationale:
              "Later fictional approval must preserve original volume evidence.",
          },
        });
        expect(renewed.status()).toBe(201);
        expect((await renewed.json()).connection_byte_limit).toBe("1000000");
        await page
          .getByRole("button", { name: "Back to alerts", exact: true })
          .click();
        await open(page);
      }
      await expect(
        page.getByText("Matched evaluations at this read: 2.", {
          exact: false,
        }),
      ).toBeVisible();
      const evidence = page.getByRole("group", {
        name: "Recorded connection volume",
        exact: true,
      });
      await expect(evidence).toHaveCount(2);
      if (role === "viewer") {
        await expect(evidence.first()).toContainText(
          "available to analysts and administrators",
        );
        await expect(
          evidence.getByText("Recorded total", { exact: true }),
        ).toHaveCount(0);
        await expect(
          page.getByText("18446744073709551614 bytes", { exact: true }),
        ).toHaveCount(0);
        await expect(
          page.getByRole("button", {
            name: "Review full normalized event",
            exact: true,
          }),
        ).toHaveCount(0);
      } else {
        const large = evidence.filter({
          hasText: "18446744073709551614 bytes",
        });
        await expect(large).toHaveCount(1);
        await expect(
          large.getByText("9223372036854775807 bytes", { exact: true }),
        ).toHaveCount(2);
        await expect(
          large.getByText("500 bytes", { exact: true }),
        ).toBeVisible();
        const edge = evidence.filter({ hasText: "501 bytes" });
        await expect(
          edge.getByText("200 bytes", { exact: true }),
        ).toBeVisible();
        await expect(
          edge.getByText("301 bytes", { exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("button", {
            name: "Review full normalized event",
            exact: true,
          }),
        ).toHaveCount(2);
        await large.scrollIntoViewIfNeeded();
        await page.screenshot({
          path: info.outputPath("original-volume-" + role + ".png"),
        });
      }
      await accessible(page);
      const references = page
        .getByText("Original source and configuration references", {
          exact: true,
        })
        .first();
      await references.click();
      await expect(
        page.getByText("Original baseline revision", { exact: true }).first(),
      ).toBeVisible();
      await filter(page, "Incidents");
      await expect(
        page.getByRole("heading", {
          name: "Investigation records",
          exact: true,
        }),
      ).toBeVisible();
      await accessible(page);
    },
  );
}

for (const changed of [
  "missing",
  "equality",
  "range",
  "zero_limit",
  "line_break",
]) {
  test(
    "inconsistent volume " + changed + " requires an explicit fresh read",
    async ({ page }) => {
      await signin(page, "analyst");
      const pattern = "**/alerts/*/evidence?*";
      let completedReads = 0;
      page.on("requestfinished", (request) => {
        if (new URL(request.url()).pathname.endsWith("/evidence"))
          completedReads++;
      });
      await page.route(pattern, async (route) => {
        const response = await route.fetch();
        expect(response.status()).toBe(200);
        const data = await response.json();
        const entry = data.items[0];
        if (changed === "missing") entry.volume = null;
        else if (changed === "equality")
          entry.volume = {
            origin_bytes: "200",
            response_bytes: "300",
            connection_byte_limit: "500",
          };
        else if (changed === "range")
          entry.volume.origin_bytes = "9223372036854775808";
        else if (changed === "zero_limit")
          entry.volume.connection_byte_limit = "0";
        else entry.volume.origin_bytes = "200\n";
        await route.fulfill({ response, json: data });
      });
      await open(page);
      await expect(
        page.getByRole("alert").filter({
          hasText:
            changed === "line_break"
              ? "The service returned an unexpected response."
              : "Original recorded volume could not be verified.",
        }),
      ).toBeVisible();
      if (changed === "line_break") {
        await expect(
          page.getByRole("group", {
            name: "Recorded connection volume",
            exact: true,
          }),
        ).toHaveCount(0);
      }
      // requestfinished is delivered after the response is rendered, so wait for the first, then require exactly one.
      await expect.poll(() => completedReads).toBeGreaterThan(0);
      expect(completedReads).toBe(1);
      await page.unroute(pattern);
      await page
        .getByRole("button", {
          name:
            changed === "line_break"
              ? "Try again"
              : "Refresh original evidence",
          exact: true,
        })
        .click();
      await expect(
        page.getByText("18446744073709551614 bytes", { exact: true }),
      ).toBeVisible();
      await expect(
        page.getByText("Original recorded volume could not be verified.", {
          exact: true,
        }),
      ).toHaveCount(0);
      await expect(
        page.getByRole("alert").filter({
          hasText: "The service returned an unexpected response.",
        }),
      ).toHaveCount(0);
      await expect.poll(() => completedReads).toBeGreaterThan(1);
      expect(completedReads).toBe(2);
    },
  );
}

test("viewer does not render unexpected counter fields in an altered response", async ({
  page,
}) => {
  await signin(page, "viewer");
  await page.route("**/alerts/*/evidence?*", async (route) => {
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const data = await response.json();
    for (const entry of data.items) {
      expect(entry.volume).toBeNull();
      entry.volume = {
        origin_bytes: "9223372036854775807",
        response_bytes: "9223372036854775807",
        connection_byte_limit: "500",
      };
    }
    await route.fulfill({ response, json: data });
  });
  await open(page);
  await expect(
    page.getByText("18446744073709551614 bytes", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("9223372036854775807 bytes", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("available to analysts and administrators", {
      exact: false,
    }),
  ).toHaveCount(2);
});

for (const role of ["admin", "analyst"] as const) {
  test(
    role +
      " prepares a cited local volume explanation and reviews its original source",
    async ({ page }, info) => {
      await signin(page, role);
      await filter(page, "Incidents");
      const response = await page.request.get(
        "/api/v1/incidents?rule_id=NET-004",
      );
      const selected = (await response.json()).items[0];
      await page
        .getByRole("button", {
          name: "Review investigation: " + selected.title,
          exact: true,
        })
        .click();
      const path = "/api/v1/incidents/" + selected.id;
      const before = await (
        await page.request.get(path + "?kind=network")
      ).json();
      const panel = page.getByRole("region", {
        name: "Investigation assistance",
        exact: true,
      });
      const prepared = page.waitForResponse(
        (r) =>
          r.request().method() === "POST" &&
          new URL(r.url()).pathname === path + "/assistance",
      );
      await panel
        .getByRole("button", {
          name: "Prepare investigation draft",
          exact: true,
        })
        .click();
      const result = await prepared;
      expect(result.status()).toBe(200);
      const output = await result.json();
      expect(output.analysis.mode).toBe("deterministic");
      expect(output.analysis.reason).toBe("disabled");
      expect(output.analysis.model_version).toBeNull();
      await expect(
        panel.getByRole("heading", {
          name: "Prepared investigation explanation",
          exact: true,
        }),
      ).toBeFocused();
      const text = panel.getByRole("region", {
        name: "Prepared explanation text",
        exact: true,
      });
      await expect(text).toContainText("connection_byte_limit_exceeded");
      await expect(text).toContainText(
        "Counter values and the numeric limit are omitted",
      );
      expect(JSON.stringify(output.bundle.minimized_evidence)).not.toContain(
        '"connection_byte_limit":',
      );
      expect(output.analysis.summary).not.toContain("18446744073709551614");
      await panel.locator(".assistance-structure > summary").click();
      const explanation = panel.locator("section").filter({
        has: page.getByRole("heading", {
          name: "Original rule explanations",
          exact: true,
        }),
      });
      await explanation
        .locator(".assistance-citations > summary")
        .first()
        .click();
      await explanation
        .getByRole("button", {
          name: "Open network alert evidence",
          exact: true,
        })
        .first()
        .click();
      await expect(
        panel.getByRole("heading", {
          name: "Cited alert evidence",
          exact: true,
        }),
      ).toBeFocused();
      await expect(
        panel.getByText("18446744073709551614 bytes", { exact: true }),
      ).toBeVisible();
      await expect(text).toHaveText(output.analysis.summary);
      await accessible(page);
      await page.screenshot({
        path: info.outputPath("volume-assistance-source.png"),
        fullPage: true,
      });
      await panel
        .getByRole("button", { name: "Back to prepared draft", exact: true })
        .click();
      await expect(
        panel.getByRole("heading", {
          name: "Prepared investigation explanation",
          exact: true,
        }),
      ).toBeFocused();
      expect(
        await (await page.request.get(path + "?kind=network")).json(),
      ).toEqual(before);
      expect(
        (await (await page.request.get(path + "/notes?kind=network")).json())
          .items,
      ).toEqual([]);
    },
  );
}
