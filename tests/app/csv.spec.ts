import { readFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import AxeBuilder from "@axe-core/playwright";
import type { APIResponse, Route } from "@playwright/test";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";
import type { CsvFile } from "../../apps/web/src/components/csv-file.ts";
import { test, expect, actorFor, type Page } from "./fixture";

const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";
async function signIn(page: Page, role = "admin") {
  const actor = await actorFor(page, role);
  await page.bringToFront();
  await page.goto("/");
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function navigate(page: Page, name: string, heading = name) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: heading, exact: true }),
  ).toBeVisible();
}
async function events(page: Page) {
  await navigate(page, "Network events");
  await expect(
    page.getByRole("checkbox", { name: /^Select event / }).first(),
  ).toBeVisible();
}
async function selected(page: Page) {
  await page
    .getByRole("checkbox", { name: /^Select event / })
    .first()
    .check();
}
async function fulfill(route: Route, response: APIResponse, body: unknown) {
  const headers = { ...response.headers() };
  delete headers["content-length"];
  delete headers["content-encoding"];
  await route.fulfill({ response, headers, json: body });
}
async function exportFile(page: Page, path: string) {
  const response = page
    .waitForResponse(
      (r) =>
        new URL(r.url()).pathname === "/api/v1/exports" &&
        r.request().method() === "POST",
    )
    .then(async (r) => {
      expect(r.status()).toBe(200);
      return r.json() as Promise<CsvFile>;
    });
  const downloaded = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download selected CSV", exact: true })
    .click();
  const [file, download] = await Promise.all([response, downloaded]);
  expect(validators.response_prepare_export_api_v1_exports_post(file)).toBe(
    true,
  );
  expect(download.suggestedFilename()).toBe(file.filename);
  await download.saveAs(path);
  const bytes = await readFile(path);
  expect(bytes).toEqual(Buffer.from(file.csv_content, "utf8"));
  expect(bytes.length).toBe(file.byte_length);
  expect(createHash("sha256").update(bytes).digest("hex")).toBe(
    file.content_sha256,
  );
  expect([...bytes.subarray(0, 3)]).toEqual([239, 187, 191]);
  await expect(
    page.getByText(/Download requested for .*Check your browser's downloads\./),
  ).toBeVisible();
  return file;
}
async function accessible(page: Page) {
  const result = await new AxeBuilder({ page }).analyze();
  expect(result.violations.map(({ id, impact }) => ({ id, impact }))).toEqual(
    [],
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
}

test("keyboard event selection downloads exact UTF8 bytes and records minimized audit facts", async ({
  page,
}, info) => {
  await signIn(page);
  await events(page);
  const choices = page.getByRole("checkbox", { name: /^Select event / });
  const first = (await choices.nth(0).getAttribute("aria-label"))!.slice(
    "Select event ".length,
  );
  const second = (await choices.nth(1).getAttribute("aria-label"))!.slice(
    "Select event ".length,
  );
  await choices.nth(0).focus();
  await page.keyboard.press("Space");
  await choices.nth(1).check();
  await expect(
    page.getByRole("checkbox", {
      name: "Select all rows on this page",
      exact: true,
    }),
  ).toHaveJSProperty("indeterminate", true);
  const file = await exportFile(page, info.outputPath("selected-events.csv"));
  expect(file.resource).toBe("events");
  expect(file.records).toEqual([
    { kind: "event", id: first },
    { kind: "event", id: second },
  ]);
  expect(file.row_count).toBe(2);
  expect(file.csv_content).toContain("'synthetic_lab");
  await accessible(page);
  await page.locator(".csv-tools").scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath("csv-events.png") });
  const audit = await page.request.get("/api/v1/audit-events", {
    params: { action: "export.prepared", resource_id: file.export_id },
  });
  expect(audit.status()).toBe(200);
  const entries = await audit.json();
  expect(entries.items).toHaveLength(1);
  const entry = entries.items[0];
  expect(entry.metadata.export).toMatchObject({
    resource: "events",
    record_count: 2,
    columns_version: 1,
    content_sha256: file.content_sha256,
  });
  expect(JSON.stringify(entry.metadata)).not.toContain(first);
  expect(JSON.stringify(entry.metadata)).not.toContain("csv_content");
  await navigate(page, "Audit", "Audit history");
  await page
    .getByRole("region", { name: "Audit event filters", exact: true })
    .locator("summary")
    .press("Enter");
  await page
    .getByLabel("Exact audit action", { exact: true })
    .fill("export.prepared");
  await page
    .getByLabel("Resource reference", { exact: true })
    .fill(file.export_id);
  await page
    .getByRole("button", { name: "Apply audit filters", exact: true })
    .click();
  await page
    .getByRole("button", {
      name: "Review audit sequence " + entry.sequence,
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("heading", { name: "Prepared metadata CSV", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(file.content_sha256, { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(/does not confirm delivery or deletion/),
  ).toBeVisible();
  await accessible(page);
});

for (const kind of ["network", "sensor", "manual"] as const) {
  test(
    "selected " + kind + " investigation downloads through the real API",
    async ({ page }, info) => {
      await signIn(page, "analyst");
      if (kind === "manual") {
        const me = await (await page.request.get("/api/v1/auth/me")).json();
        const created = await page.request.post("/api/v1/incidents", {
          headers: { Origin: origin, "X-CSRF-Token": me.csrf_token },
          data: {
            operation_id: crypto.randomUUID(),
            title: '=1+1,"Lab🩺"',
            summary: "Reviewed synthetic literal CSV case.",
          },
        });
        expect(created.status()).toBe(200);
      }
      await navigate(page, "Incidents");
      await page
        .getByRole("combobox", { name: "Record type", exact: true })
        .selectOption(kind);
      await page
        .getByRole("button", { name: "Apply incidents filters", exact: true })
        .click();
      await page
        .getByRole("checkbox", { name: /^Select investigation / })
        .first()
        .check();
      const file = await exportFile(
        page,
        info.outputPath(kind + "-incident.csv"),
      );
      expect(file.resource).toBe("incidents");
      expect(file.records).toHaveLength(1);
      expect(file.records[0].kind).toBe(kind);
      if (kind === "manual")
        expect(file.csv_content).toContain('"\'=1+1,""Lab🩺"""');
      await accessible(page);
      if (kind === "manual") {
        await page.locator(".csv-tools").scrollIntoViewIfNeeded();
        await page.screenshot({ path: info.outputPath("csv-incidents.png") });
      }
    },
  );
}

test("event selection clears on filters, refresh and opening a record", async ({
  page,
}) => {
  await signIn(page, "analyst");
  await events(page);
  const all = page.getByRole("checkbox", {
    name: "Select all rows on this page",
    exact: true,
  });
  await all.check();
  await selected(page);
  await page
    .getByRole("combobox", { name: "Transport", exact: true })
    .selectOption("tcp");
  await page
    .getByRole("button", { name: "Apply event filters", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Download selected CSV", exact: true }),
  ).toBeDisabled();
  await selected(page);
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Download selected CSV", exact: true }),
  ).toBeDisabled();
  await selected(page);
  await page
    .getByRole("button", { name: /^Review event / })
    .first()
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Normalized network event",
      exact: true,
    }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Back to network events", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Download selected CSV", exact: true }),
  ).toBeDisabled();
});

test("viewers read investigations without export controls or API authority", async ({
  page,
}) => {
  await signIn(page, "viewer");
  await navigate(page, "Incidents");
  await expect(
    page.getByRole("region", { name: "Human investigation records" }),
  ).toBeVisible();
  await expect(page.getByRole("checkbox", { name: /^Select/ })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Download selected CSV", exact: true }),
  ).toHaveCount(0);
  const me = await (await page.request.get("/api/v1/auth/me")).json();
  const response = await page.request.post("/api/v1/exports", {
    headers: { Origin: origin, "X-CSRF-Token": me.csrf_token },
    data: {
      resource: "incidents",
      records: [{ kind: "manual", id: crypto.randomUUID() }],
    },
  });
  expect(response.status()).toBe(403);
  expect(await response.text()).not.toContain("csv_content");
});

for (const corruption of ["selection", "content"] as const) {
  test(
    "schema-valid " +
      corruption +
      " mismatch cannot download or automatically retry",
    async ({ page }) => {
      await signIn(page, "analyst");
      await events(page);
      await selected(page);
      let writes = 0,
        downloads = 0;
      page.on("download", () => downloads++);
      await page.route("**/api/v1/exports", async (route) => {
        writes++;
        const response = await route.fetch();
        expect(response.status()).toBe(200);
        const file = await response.json();
        if (corruption === "selection")
          file.records[0].id = crypto.randomUUID();
        else
          file.csv_content = file.csv_content.replace(
            "'synthetic_lab",
            "'synthetic_lax",
          );
        expect(
          validators.response_prepare_export_api_v1_exports_post(file),
        ).toBe(true);
        await fulfill(route, response, file);
      });
      await page
        .getByRole("button", { name: "Download selected CSV", exact: true })
        .click();
      await expect(
        page
          .getByRole("group", { name: "Selected metadata CSV", exact: true })
          .getByRole("alert"),
      ).toContainText("A download was not requested.");
      expect(downloads).toBe(0);
      expect(writes).toBe(1);
    },
  );
}

for (const transition of ["navigation", "sign-out"] as const) {
  test(
    "late preparation cannot download after " + transition,
    async ({ page }) => {
      await signIn(page, "analyst");
      await events(page);
      await selected(page);
      let release!: () => void, prepared!: () => void, finished!: () => void;
      const held = new Promise<void>((resolve) => {
        release = resolve;
      });
      const reached = new Promise<void>((resolve) => {
        prepared = resolve;
      });
      const settled = new Promise<void>((resolve) => {
        finished = resolve;
      });
      let writes = 0,
        downloads = 0;
      page.on("download", () => downloads++);
      await page.route("**/api/v1/exports", async (route) => {
        writes++;
        const response = await route.fetch();
        expect(response.status()).toBe(200);
        const file = await response.json();
        prepared();
        await held;
        try {
          await fulfill(route, response, file);
        } finally {
          finished();
        }
      });
      await page
        .getByRole("button", { name: "Download selected CSV", exact: true })
        .evaluate((button) => {
          (button as HTMLButtonElement).click();
          (button as HTMLButtonElement).click();
        });
      await reached;
      await expect(
        page.getByRole("button", { name: "Preparing CSV…", exact: true }),
      ).toBeDisabled();
      const cancelled = page.waitForEvent(
        "requestfailed",
        (request) => new URL(request.url()).pathname === "/api/v1/exports",
      );
      if (transition === "navigation") await navigate(page, "Overview");
      else {
        await page
          .getByRole("button", { name: "Sign out", exact: true })
          .click();
        await expect(
          page.getByRole("button", { name: "Sign in", exact: true }),
        ).toBeVisible();
      }
      expect((await cancelled).failure()?.errorText).toContain("ABORTED");
      release();
      await settled;
      expect(downloads).toBe(0);
      expect(writes).toBe(1);
      if (transition === "navigation") {
        await events(page);
        await expect(
          page.getByRole("button", {
            name: "Download selected CSV",
            exact: true,
          }),
        ).toBeDisabled();
      }
    },
  );
}

test("incident selection clears on a real next page", async ({ page }) => {
  await signIn(page, "analyst");
  const me = await (await page.request.get("/api/v1/auth/me")).json();
  for (let index = 0; index < 21; index++) {
    const response = await page.request.post("/api/v1/incidents", {
      headers: { Origin: origin, "X-CSRF-Token": me.csrf_token },
      data: {
        operation_id: crypto.randomUUID(),
        title: "CSV page fixture " + crypto.randomUUID(),
        summary: "Owned synthetic pagination acceptance.",
      },
    });
    expect(response.status()).toBe(200);
  }
  await navigate(page, "Incidents");
  await page
    .getByRole("combobox", { name: "Record type", exact: true })
    .selectOption("manual");
  await page
    .getByRole("button", { name: "Apply incidents filters", exact: true })
    .click();
  await page
    .getByRole("checkbox", {
      name: "Select all rows on this page",
      exact: true,
    })
    .check();
  await expect(
    page.getByRole("button", { name: "Download selected CSV", exact: true }),
  ).toBeEnabled();
  const next = page.getByRole("button", {
    name: "Next page of investigations",
    exact: true,
  });
  await expect(next).toBeEnabled();
  await next.click();
  await expect(
    page.getByRole("button", { name: "Download selected CSV", exact: true }),
  ).toBeDisabled();
  await expect(
    page.getByRole("checkbox", {
      name: "Select all rows on this page",
      exact: true,
    }),
  ).not.toBeChecked();
});
