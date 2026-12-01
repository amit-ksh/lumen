import { test, expect, type Page } from "./fixture";

type TraceWindow = Window & { visibilityTrace?: unknown[] };

/** The landing keeps sign-in in a dialog: an anonymous visit shows it once the person asks. */
/** The landing keeps every session state in the access dialog; open it without a sign-in. */
async function openAccess(page: Page) {
  await page
    .getByRole("button", { name: "Open the lab", exact: true })
    .first()
    .click();
}

async function expectSignInForm(page: Page) {
  const field = page.getByLabel("Workspace", { exact: true });
  const openLab = page.getByRole("button", {
    name: "Open the lab",
    exact: true,
  });
  await expect(field.or(openLab.first()).first()).toBeVisible();
  const access = page.getByRole("dialog", { name: "Workspace access" });
  await expect(async () => {
    if (!(await access.isVisible()))
      await openLab.first().click({ timeout: 2_000 });
    await expect(access).toBeVisible({ timeout: 1_000 });
  }).toPass({ timeout: 30_000 });
  await expect(field).toBeVisible();
}

test("a queued restore stays hidden until a remote authentication transition settles", async ({
  page,
}) => {
  let entered!: () => void, release!: () => void;
  const arrived = new Promise<void>((resolve) => {
    entered = resolve;
  });
  const holding = new Promise<void>((resolve) => {
    release = resolve;
  });
  let reads = 0;
  await page.route("**/api/v1/auth/me", async (route) => {
    reads++;
    if (reads !== 1) return route.continue();
    const response = await route.fetch();
    entered();
    await holding;
    await route.fulfill({ response }).catch(() => undefined);
  });
  let nonce: string | undefined;
  try {
    await page.bringToFront();
    await page.goto("/");
    await arrived;
    const aborted = page.waitForEvent("requestfailed", {
      predicate: (request) =>
        new URL(request.url()).pathname === "/api/v1/auth/me",
    });
    nonce = await page.evaluate(() => {
      const channel = new BroadcastChannel("lumen-session");
      (
        window as Window & { testSessionChannel?: BroadcastChannel }
      ).testSessionChannel = channel;
      const id = crypto.randomUUID();
      channel.postMessage({ phase: "begin", id });
      return id;
    });
    await aborted;
    release();
    // After the canceled transport settles, pending cross-tab authority must
    // still block a replacement read and the sign-in/workspace views.
    await page.waitForLoadState("networkidle");
    expect(reads).toBe(1);
    await openAccess(page);
    await expect(
      page.getByRole("heading", { name: "Checking your session", exact: true }),
    ).toBeVisible();
    await expect(page.getByLabel("Workspace", { exact: true })).toHaveCount(0);
  } finally {
    release();
    await page.evaluate((id) => {
      const channel = (
        window as Window & { testSessionChannel?: BroadcastChannel }
      ).testSessionChannel;
      if (id) channel?.postMessage({ phase: "settled", id });
      channel?.close();
    }, nonce);
  }
  await expectSignInForm(page);
});
async function trace(page: Page) {
  await page.addInitScript(() => {
    const events: unknown[] = [];
    (window as TraceWindow).visibilityTrace = events;
    for (const name of [
      "focus",
      "blur",
      "pageshow",
      "pagehide",
      "visibilitychange",
    ])
      window.addEventListener(
        name,
        () => {
          events.push({
            event: name,
            hidden: document.hidden,
            focus: document.hasFocus(),
            at: performance.now(),
          });
        },
        true,
      );
  });
}
async function diagnostics(page: Page) {
  return page.evaluate(() => ({
    hidden: document.hidden,
    visibility: document.visibilityState,
    focus: document.hasFocus(),
    events: (window as TraceWindow).visibilityTrace,
    authReads: performance
      .getEntriesByType("resource")
      .filter((entry) => new URL(entry.name).pathname === "/api/v1/auth/me")
      .map((entry) => ({ start: entry.startTime, duration: entry.duration })),
  }));
}

test("a visible suspended restore settles without another focus or pageshow event", async ({
  page,
}) => {
  await trace(page);
  let entered!: () => void, release!: () => void;
  const arrived = new Promise<void>((resolve) => {
    entered = resolve;
  });
  const holding = new Promise<void>((resolve) => {
    release = resolve;
  });
  let reads = 0;
  await page.route("**/api/v1/auth/me", async (route) => {
    reads++;
    if (reads !== 1) return route.continue();
    const response = await route.fetch();
    entered();
    await holding;
    await route.fulfill({ response }).catch(() => undefined);
  });
  try {
    await page.bringToFront();
    await page.goto("/");
    await arrived;
    await expect
      .poll(() => page.evaluate(() => document.visibilityState))
      .toBe("visible");
    // Model a missing/delayed resume signal after suspension. A visible
    // workspace must settle rather than depend on another focus event.
    await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
    release();
    await expectSignInForm(page);
  } catch (error) {
    console.log(
      "visible_suspended_restore",
      JSON.stringify({ reads, ...(await diagnostics(page)) }),
    );
    throw error;
  } finally {
    release();
  }
});

test("foreground anonymous tabs finish restoration after repeated background navigation", async ({
  page,
  context,
}, info) => {
  // Real tab switches exercise browser visibility delivery, including hydration.
  for (let iteration = 0; iteration < 20; iteration++) {
    const current = await context.newPage();
    await trace(current);
    try {
      await page.bringToFront();
      await current.goto("/");
      await current.bringToFront();
      await expect
        .poll(() => current.evaluate(() => document.visibilityState))
        .toBe("visible");
      await expectSignInForm(current);
    } catch (error) {
      await info.attach("visibility-diagnostics", {
        body: Buffer.from(
          JSON.stringify({ iteration, ...(await diagnostics(current)) }),
        ),
        contentType: "application/json",
      });
      throw error;
    } finally {
      await current.close();
    }
  }
});

test("foreground transition during a delayed restore discards old authority and settles", async ({
  page,
  context,
}, info) => {
  await trace(page);
  let entered!: () => void, release!: () => void;
  const arrived = new Promise<void>((resolve) => {
    entered = resolve;
  });
  const holding = new Promise<void>((resolve) => {
    release = resolve;
  });
  let reads = 0;
  await page.route("**/api/v1/auth/me", async (route) => {
    reads++;
    if (reads !== 1) return route.continue();
    const response = await route.fetch();
    entered();
    await holding;
    await route.fulfill({ response }).catch(() => undefined);
  });
  const other = await context.newPage();
  try {
    await page.bringToFront();
    await page.goto("/");
    await arrived;
    // Headless Chromium keeps background targets visible. Inject the platform
    // visibility signals while retaining the actual HTTP/React/session path.
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", {
        configurable: true,
        value: true,
      });
      document.dispatchEvent(new Event("visibilitychange"));
      Object.defineProperty(document, "hidden", {
        configurable: true,
        value: false,
      });
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("focus"));
      window.dispatchEvent(new Event("pageshow"));
      Reflect.deleteProperty(document, "hidden");
    });
    release();
    await expect
      .poll(() => page.evaluate(() => document.visibilityState))
      .toBe("visible");
    await expectSignInForm(page);
  } catch (error) {
    await info.attach("delayed-restore-diagnostics", {
      body: Buffer.from(
        JSON.stringify({ reads, ...(await diagnostics(page)) }),
      ),
      contentType: "application/json",
    });
    throw error;
  } finally {
    release();
    await other.close();
  }
});

for (const unavailable of [false, true]) {
  test(
    "a visible session check recovers after a missed visibility notification" +
      (unavailable ? " without retrying a terminal failure" : ""),
    async ({ page }) => {
      if (unavailable) {
        await page.clock.install();
        await page.route("**/api/v1/auth/me", (route) =>
          route.fulfill({ status: 503, json: {} }),
        );
      }
      let reads = 0;
      page.on("request", (request) => {
        if (new URL(request.url()).pathname === "/api/v1/auth/me") reads++;
      });
      await page.addInitScript(() => {
        const state = window as Window & { testInitiallyHidden?: boolean };
        state.testInitiallyHidden = true;
        Object.defineProperty(document, "hidden", {
          configurable: true,
          get: () => state.testInitiallyHidden,
        });
        Object.defineProperty(document, "visibilityState", {
          configurable: true,
          get: () => (state.testInitiallyHidden ? "hidden" : "visible"),
        });
      });
      await page.bringToFront();
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      await openAccess(page);
      await expect(
        page.getByRole("heading", {
          name: "Checking your session",
          exact: true,
        }),
      ).toBeVisible();
      expect(reads).toBe(0);
      await page.evaluate(() => {
        (
          window as Window & { testInitiallyHidden?: boolean }
        ).testInitiallyHidden = false;
      });
      if (unavailable) {
        await expect(
          page.getByRole("heading", {
            name: "Session unavailable",
            exact: true,
          }),
        ).toBeVisible();
        await page.clock.fastForward(5_000);
        await page.waitForLoadState("networkidle");
        await expect(
          page.getByRole("heading", {
            name: "Session unavailable",
            exact: true,
          }),
        ).toBeVisible();
      } else await expectSignInForm(page);
      expect(reads).toBe(1);
    },
  );
}
