import { readFileSync } from "node:fs";
import { request } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import {
  openSignIn,
  test,
  expect,
  actorFor,
  captureJson,
  type Page,
} from "./fixture";
import type { UserRecord } from "../../apps/web/src/components/user-intent.ts";

const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const origin = "http://127.0.0.1:3100";
async function read(page: Page, path: string) {
  const response = await page.request.get(path);
  expect(response.status()).toBe(200);
  return response.json();
}
async function headers(page: Page) {
  const identity = await read(page, "/api/v1/auth/me");
  return { Origin: origin, "X-CSRF-Token": identity.csrf_token as string };
}
async function signIn(page: Page, role = "admin") {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(accounts.workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  const loginStatus = page
    .waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/api/v1/auth/login",
    )
    .then((response) => response.status());
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  expect(await loginStatus).toBe(200);
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}
async function navigate(page: Page) {
  await page
    .getByRole("navigation", { name: "Main navigation", exact: true })
    .getByRole("button", { name: "Users", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Users", exact: true }),
  ).toBeVisible();
}
async function openUser(page: Page, user: UserRecord) {
  await navigate(page);
  for (let n = 0; n < 20; n++) {
    await expect(
      page.getByRole("navigation", {
        name: "Workspace user pages",
        exact: true,
      }),
    ).toBeVisible();
    if (
      await page
        .getByRole("button", {
          name: "Review user " + user.username,
          exact: true,
        })
        .count()
    )
      break;
    await page
      .getByRole("navigation", { name: "Workspace user pages", exact: true })
      .getByRole("button", { name: "Next page", exact: true })
      .click();
  }
  await page
    .getByRole("button", { name: "Review user " + user.username, exact: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Workspace user details", exact: true }),
  ).toBeVisible();
}
async function seedUser(page: Page) {
  const username = "owned-" + crypto.randomUUID(),
    password = crypto.randomUUID();
  const response = await page.request.post("/api/v1/users", {
    headers: await headers(page),
    data: {
      username,
      password,
      display_name: "Fictional owned browser account",
      role: "viewer",
    },
  });
  expect(response.status()).toBe(201);
  return { user: (await response.json()) as UserRecord, password };
}
async function createDraft(page: Page, username: string, password: string) {
  await page
    .getByRole("button", { name: "Create workspace user", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByLabel("New username", { exact: true }),
  ).toBeFocused();
  await dialog.getByLabel("New username", { exact: true }).fill(username);
  await dialog
    .getByLabel("New display name", { exact: true })
    .fill(
      "Fictional <img src=x onerror=\"document.documentElement.dataset.unsafe='yes'\">",
    );
  await dialog.getByLabel("Initial password", { exact: true }).fill(password);
  await dialog
    .getByLabel("Confirm initial password", { exact: true })
    .fill(password);
  await dialog
    .getByRole("combobox", { name: "Workspace role", exact: true })
    .selectOption("viewer");
}
async function review(page: Page) {
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("button", { name: "Review user change", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", {
      name: "Review workspace user change",
      exact: true,
    }),
  ).toBeFocused();
  await dialog.getByRole("checkbox").check();
}
async function approve(page: Page, kind: "create" | "access" | "revoke") {
  const matches = (url: URL) =>
    /\/api\/v1\/users(?:\/[a-f0-9-]+(?:\/revoke-sessions)?)?$/.test(
      url.pathname,
    );
  const result = await captureJson(
    page,
    kind === "access" ? "PATCH" : "POST",
    matches,
    () =>
      page
        .getByRole("dialog")
        .getByRole("button", {
          name:
            kind === "create"
              ? "Approve user creation"
              : kind === "access"
                ? "Approve access change"
                : "Approve session revocation",
          exact: true,
        })
        .click(),
  );
  expect(result.status).toBe(kind === "create" ? 201 : 200);
  return result.body as UserRecord;
}

async function accessible(page: Page) {
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map((item) => ({
      id: item.id,
      targets: item.nodes.map((node) => node.target),
    })),
  ).toEqual([]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
}
async function assertNoPasswordStorage(page: Page, password: string) {
  expect(
    await page.evaluate(
      (value) => JSON.stringify([localStorage, sessionStorage]).includes(value),
      password,
    ),
  ).toBe(false);
}

test.afterEach(async ({ page }) => {
  try {
    await page.evaluate(() => {
      for (const input of document.querySelectorAll<HTMLInputElement>(
        'input[type="password"]',
      )) {
        input.value = "";
        input.removeAttribute("value");
      }
    });
  } catch {
    /* No password or failure details are logged. */
  }
});

test("administrator creates a safe user and reviews access/session lifecycle without exposing the initial password", async ({
  page,
}, info) => {
  test.setTimeout(60_000);
  await signIn(page);
  await navigate(page);
  const username = "created-" + info.project.name + "-" + crypto.randomUUID(),
    password = crypto.randomUUID();
  await createDraft(page, username, password);
  await accessible(page);
  await review(page);
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator('input[type="password"]')).toHaveCount(0);
  expect((await dialog.innerText()).includes(password)).toBe(false);
  await assertNoPasswordStorage(page, password);
  await accessible(page);
  await dialog.getByRole("button", { name: "Edit draft", exact: true }).click();
  await expect(
    dialog.getByLabel("Initial password", { exact: true }),
  ).toHaveValue("");
  await expect(
    dialog.getByLabel("New username", { exact: true }),
  ).toBeFocused();
  await dialog.getByLabel("Initial password", { exact: true }).fill(password);
  await dialog
    .getByLabel("Confirm initial password", { exact: true })
    .fill(password);
  await review(page);
  await page.screenshot({ path: info.outputPath("user-review.png") });
  const created = await approve(page, "create");
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("region", { name: "Workspace user details", exact: true }),
  ).toBeVisible();
  expect([
    created.username,
    created.role,
    created.active,
    created.version,
  ]).toEqual([username, "viewer", true, 1]);
  expect(
    await page.evaluate(() => document.documentElement.dataset.unsafe),
  ).toBeUndefined();
  await assertNoPasswordStorage(page, password);
  expect(
    Object.hasOwn(await read(page, `/api/v1/users/${created.id}`), "password"),
  ).toBe(false);
  const other = await request.newContext({ baseURL: origin });
  try {
    const login = await other.post("/api/v1/auth/login", {
      headers: { Origin: origin },
      data: { tenant_slug: accounts.workspace, username, password },
    });
    expect(login.status()).toBe(200);
    await page
      .getByRole("button", { name: "Change user access", exact: true })
      .click();
    await dialog
      .getByRole("combobox", { name: "Workspace role", exact: true })
      .selectOption("analyst");
    await review(page);
    const changed = await approve(page, "access");
    expect([changed.role, changed.version]).toEqual(["analyst", 2]);
    await expect(dialog).toHaveCount(0);
    expect((await other.get("/api/v1/auth/me")).status()).toBe(401);
    const again = await other.post("/api/v1/auth/login", {
      headers: { Origin: origin },
      data: { tenant_slug: accounts.workspace, username, password },
    });
    expect(again.status()).toBe(200);
    await page
      .getByRole("button", { name: "Revoke user sessions", exact: true })
      .click();
    await review(page);
    await approve(page, "revoke");
    await expect(dialog).toHaveCount(0);
    await expect(
      page.getByText(
        /Session revocation response acknowledged for this account/,
      ),
    ).toBeVisible();
    expect((await other.get("/api/v1/auth/me")).status()).toBe(401);
    expect(
      (
        await other.post("/api/v1/auth/login", {
          headers: { Origin: origin },
          data: { tenant_slug: accounts.workspace, username, password },
        })
      ).status(),
    ).toBe(200);
    await page
      .getByRole("button", { name: "Change user access", exact: true })
      .click();
    await dialog
      .getByRole("checkbox", { name: "Account active", exact: true })
      .uncheck();
    await review(page);
    const inactive = await approve(page, "access");
    expect([inactive.active, inactive.version]).toEqual([false, 3]);
    await expect(dialog).toHaveCount(0);
    expect((await other.get("/api/v1/auth/me")).status()).toBe(401);
    expect(
      (
        await other.post("/api/v1/auth/login", {
          headers: { Origin: origin },
          data: { tenant_slug: accounts.workspace, username, password },
        })
      ).status(),
    ).toBe(401);
    await page
      .getByRole("button", { name: "Change user access", exact: true })
      .click();
    await dialog
      .getByRole("checkbox", { name: "Account active", exact: true })
      .check();
    await review(page);
    const active = await approve(page, "access");
    expect(active.version).toBe(4);
    await expect(dialog).toHaveCount(0);
    await page
      .getByRole("button", { name: "Change user access", exact: true })
      .click();
    await review(page);
    const unchanged = await approve(page, "access");
    expect(unchanged.version).toBe(4);
    await expect(dialog).toHaveCount(0);
    await accessible(page);
    await page.screenshot({
      path: info.outputPath("user-access-history-state.png"),
    });
  } finally {
    await other.dispose();
  }
});

for (const kind of ["create", "access", "revoke"] as const)
  test(`lost ${kind} response requires account review without automatic mutation retry`, async ({
    page,
  }) => {
    await signIn(page);
    const owned = kind === "create" ? undefined : await seedUser(page);
    const username = owned?.user.username ?? "lost-" + crypto.randomUUID();
    if (owned) {
      await openUser(page, owned.user);
      await page
        .getByRole("button", {
          name:
            kind === "access" ? "Change user access" : "Revoke user sessions",
          exact: true,
        })
        .click();
      if (kind === "access")
        await page
          .getByRole("dialog")
          .getByRole("combobox", { name: "Workspace role", exact: true })
          .selectOption("analyst");
    } else {
      await navigate(page);
      await createDraft(page, username, crypto.randomUUID());
    }
    await review(page);
    let attempts = 0;
    let committed: string | undefined = owned?.user.id;
    const url = "**/api/v1/users**";
    await page.route(url, async (route) => {
      if (!["POST", "PATCH"].includes(route.request().method()))
        return route.continue();
      attempts++;
      const response = await route.fetch();
      expect(response.status()).toBe(kind === "create" ? 201 : 200);
      const result = await response.json();
      if (kind === "create") committed = result.id;
      await route.abort("failed");
    });
    await page
      .getByRole("dialog")
      .getByRole("button", {
        name:
          kind === "create"
            ? "Approve user creation"
            : kind === "access"
              ? "Approve access change"
              : "Approve session revocation",
        exact: true,
      })
      .click();
    await expect(
      page
        .getByRole("dialog")
        .getByText("The response was not confirmed.", { exact: true }),
    ).toBeVisible();
    expect(attempts).toBe(1);
    await expect(
      page.getByRole("dialog").getByRole("button", { name: /^Approve/ }),
    ).toHaveCount(0);
    await page.unroute(url);
    const current = await read(page, `/api/v1/users/${committed}`);
    expect(current.username).toBe(username);
    expect(current.version).toBe(kind === "access" ? 2 : 1);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Refresh and review", exact: true })
      .click();
    // Editor dialogs only: the sign-in dialog may open once the session ends.
    await expect(
      page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
    ).toHaveCount(0);
    expect(attempts).toBe(1);
  });

test("competing access approval rejects the stale draft and requires a fresh review", async ({
  page,
}) => {
  await signIn(page);
  const { user } = await seedUser(page);
  await openUser(page, user);
  await page
    .getByRole("button", { name: "Change user access", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("combobox", { name: "Workspace role", exact: true })
    .selectOption("analyst");
  await review(page);
  const concurrent = await page.request.patch(`/api/v1/users/${user.id}`, {
    headers: await headers(page),
    data: { version: 1, active: false },
  });
  expect(concurrent.status()).toBe(200);
  let attempts = 0;
  page.on("request", (r) => {
    if (
      r.method() === "PATCH" &&
      new URL(r.url()).pathname === `/api/v1/users/${user.id}`
    )
      attempts++;
  });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve access change", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("The change was not accepted.", { exact: true }),
  ).toBeVisible();
  expect(attempts).toBe(1);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Refresh and review", exact: true })
    .click();
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Change user access", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("checkbox", { name: "Account active", exact: true }),
  ).not.toBeChecked();
  expect(attempts).toBe(1);
});

test("a schema-valid wrong account acknowledgement cannot claim the requested access change", async ({
  page,
}) => {
  await signIn(page);
  const { user } = await seedUser(page);
  await openUser(page, user);
  await page
    .getByRole("button", { name: "Change user access", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("combobox", { name: "Workspace role", exact: true })
    .selectOption("analyst");
  await review(page);
  let attempts = 0;
  await page.route(`**/api/v1/users/${user.id}`, async (route) => {
    if (route.request().method() !== "PATCH") return route.continue();
    attempts++;
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    const result = await response.json();
    result.id = crypto.randomUUID();
    await route.fulfill({ response, json: result });
  });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve access change", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  expect(attempts).toBe(1);
  await expect(
    page.getByText(/Account permissions confirmed at version/),
  ).toHaveCount(0);
});

for (const kind of ["access", "revoke"] as const)
  test(`self ${kind} hides old administrator authority after a real mutation`, async ({
    page,
  }) => {
    await signIn(page);
    const identity = await read(page, "/api/v1/auth/me");
    await openUser(page, identity.user);
    await page
      .getByRole("button", {
        name: kind === "access" ? "Change user access" : "Revoke user sessions",
        exact: true,
      })
      .click();
    if (kind === "access")
      await page
        .getByRole("dialog")
        .getByRole("combobox", { name: "Workspace role", exact: true })
        .selectOption("viewer");
    await review(page);
    await approve(page, kind);
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
    // Editor dialogs only: the sign-in dialog may open once the session ends.
    await expect(
      page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
    ).toHaveCount(0);
    await expect(
      page.getByRole("region", { name: "Workspace user details", exact: true }),
    ).toHaveCount(0);
    expect((await page.request.get("/api/v1/users")).status()).toBe(401);
  });

test("viewer and analyst cannot read or administer workspace users", async ({
  page,
}) => {
  for (const role of ["viewer", "analyst"]) {
    await signIn(page, role);
    await expect(
      page
        .getByRole("navigation", { name: "Main navigation", exact: true })
        .getByRole("button", { name: "Users", exact: true }),
    ).toHaveCount(0);
    expect((await page.request.get("/api/v1/users")).status()).toBe(403);
    const identity = await read(page, "/api/v1/auth/me");
    const proof = await headers(page);
    expect(
      (await page.request.get(`/api/v1/users/${identity.user.id}`)).status(),
    ).toBe(403);
    expect(
      (
        await page.request.patch(`/api/v1/users/${identity.user.id}`, {
          headers: proof,
          data: { version: 1, role: "admin" },
        })
      ).status(),
    ).toBe(403);
    expect(
      (
        await page.request.post(
          `/api/v1/users/${identity.user.id}/revoke-sessions`,
          { headers: proof },
        )
      ).status(),
    ).toBe(403);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        name: "Sign in to your workspace",
        exact: true,
      }),
    ).toBeVisible();
  }
});

test("failed current account reads cannot create a replacement draft and sign-out clears an unsent password", async ({
  page,
  context,
}) => {
  await signIn(page);
  const { user } = await seedUser(page);
  await openUser(page, user);
  const url = `**/api/v1/users/${user.id}`;
  await page.route(url, (route) =>
    route.fulfill({
      status: 503,
      json: { untrusted: "Hidden user diagnostic" },
    }),
  );
  await page
    .getByRole("button", { name: "Change user access", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog")
      .getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Review user change", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Cancel", exact: true })
    .click();
  await page.unroute(url);
  await navigate(page);
  const password = crypto.randomUUID();
  await createDraft(page, "unsent-" + crypto.randomUUID(), password);
  const other = await context.newPage();
  await other.goto("/");
  await expect(
    other.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await other.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      name: "Sign in to your workspace",
      exact: true,
    }),
  ).toBeVisible();
  // Editor dialogs only: the sign-in dialog may open once the session ends.
  await expect(
    page.getByRole("dialog").and(page.locator(":not(.lp-dialog)")),
  ).toHaveCount(0);
  await assertNoPasswordStorage(page, password);
  await other.close();
});

test("anonymous restore failure allows explicit fresh sign-in without retrying the read", async ({
  page,
}) => {
  let checks = 0;
  let logins = 0;
  await page.route("**/api/v1/auth/me", async (route) => {
    if (route.request().method() === "GET" && ++checks === 1)
      await route.abort("connectionreset");
    else await route.continue();
  });
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      new URL(request.url()).pathname === "/api/v1/auth/login"
    )
      logins++;
  });
  await signIn(page);
  expect(checks).toBe(1);
  expect(logins).toBe(1);
  const identity = await read(page, "/api/v1/auth/me");
  expect(identity.user.role).toBe("admin");
  await expect(
    page.getByRole("heading", { name: "Session unavailable", exact: true }),
  ).toHaveCount(0);
});
