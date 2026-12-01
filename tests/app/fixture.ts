import {
  test as base,
  expect,
  request,
  type APIRequestContext,
  type APIResponse,
  type Page,
  type Route,
  type Request,
} from "@playwright/test";
import { readFileSync } from "node:fs";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";

type Role = "admin" | "analyst" | "viewer";
type Actor = { username: string; password: string };
type Authority = { client: APIRequestContext; csrf: string };
type WorkerFixtures = {
  authority: Authority;
  mappingDevice: Outputs["create_device_api_v1_devices_post"];
};
type CaseFixtures = { isolatedActors: void };
const accounts = JSON.parse(
  readFileSync(process.env.LUMEN_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string; authorities: Record<string, Actor> };
const origin = "http://127.0.0.1:3100";
const providers = new WeakMap<Page, (role: Role) => Promise<Actor>>();

async function waitForSetupWindow(
  response: APIResponse,
  extend?: (delay: number) => void,
) {
  expect((await response.json()).error.code).toBe("rate_limited");
  const retry = response.headers()["retry-after"];
  expect(retry).toMatch(/^[1-9][0-9]?$/);
  const seconds = Number(retry);
  expect(seconds).toBeLessThanOrEqual(60);
  const delay = seconds * 1000 + 100;
  extend?.(delay);
  console.log("setup_rate_window_wait_ms:", delay);
  await new Promise((resolve) => setTimeout(resolve, delay));
}

export const test = base.extend<CaseFixtures, WorkerFixtures>({
  mappingDevice: [
    async ({ authority }, use) => {
      const created = await authority.client.post("/api/v1/devices", {
        headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
        data: {
          asset_tag: "IDENTITY-" + crypto.randomUUID().toUpperCase(),
          name: "Fictional static identity lab",
          profile: "other",
          description: "Owned synthetic browser identity fixture",
        },
      });
      expect(created.status()).toBe(201);
      await use(await created.json());
    },
    { scope: "worker" },
  ],
  authority: [
    async ({}, use, info) => {
      const actor = accounts.authorities[info.project.name];
      if (!actor) throw new Error("Owned browser setup account required");
      const client = await request.newContext({ baseURL: origin });
      try {
        const authenticate = () =>
          client.post("/api/v1/auth/login", {
            headers: { Origin: origin },
            data: { tenant_slug: accounts.workspace, ...actor },
          });
        let login = await authenticate();
        if (login.status() === 429) {
          await waitForSetupWindow(login);
          login = await authenticate();
        }
        expect(login.status()).toBe(200);
        const session = await login.json();
        await use({ client, csrf: session.csrf_token });
      } finally {
        await client.dispose();
      }
    },
    { scope: "worker", timeout: 90_000 },
  ],
  isolatedActors: [
    async ({ page, authority }, use, info) => {
      const transportFailures: {
        method: string;
        path: string;
        error: string;
      }[] = [];
      page.on("requestfailed", (request: Request) => {
        const url = new URL(request.url());
        if (url.origin !== origin || !url.pathname.startsWith("/api/v1/"))
          return;
        const error = request.failure()?.errorText ?? "unknown";
        transportFailures.push({
          method: request.method(),
          path: url.pathname.replace(
            /[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/g,
            ":id",
          ),
          error: /^net::ERR_[A-Z_]+$/.test(error)
            ? error
            : "other_transport_failure",
        });
        if (transportFailures.length > 40) transportFailures.shift();
      });
      const actors = new Map<Role, Actor>();
      providers.set(page, async (role) => {
        const existing = actors.get(role);
        if (existing) return existing;
        const actor = {
          username: "e2e-" + crypto.randomUUID(),
          password: crypto.randomUUID(),
        };
        const provision = () =>
          authority.client.post("/api/v1/users", {
            headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
            data: { ...actor, role, display_name: "Fictional case " + role },
          });
        let created = await provision();
        if (created.status() === 429) {
          // Setup alone waits out a known rejection; UI writes are never retried.
          await waitForSetupWindow(created, (delay) =>
            info.setTimeout(info.timeout + delay),
          );
          created = await provision();
        }
        expect(created.status()).toBe(201);
        actors.set(role, actor);
        return actor;
      });
      try {
        await use();
      } finally {
        providers.delete(page);
        if (info.status !== info.expectedStatus)
          console.log(
            "browser_api_transport_failures:",
            JSON.stringify(transportFailures),
          );
      }
    },
    { auto: true },
  ],
});

export async function openSignIn(page: Page) {
  await page.bringToFront();
  await page.goto("/");
  await page.bringToFront();
  await expect
    .poll(() => page.evaluate(() => document.visibilityState))
    .toBe("visible");
  const form = page.getByRole("heading", {
    name: "Sign in to your workspace",
    exact: true,
  });
  const unavailable = page.getByRole("heading", {
    name: "Session unavailable",
    exact: true,
  });
  // The landing keeps sign-in in a dialog: open it unless the session already did.
  // The header button; phones hide the section links but keep this button.
  const openLab = page
    .getByRole("button", { name: "Open the lab", exact: true })
    .first();
  await expect(form.or(unavailable).or(openLab).first()).toBeVisible({
    timeout: 30_000,
  });
  const access = page.getByRole("dialog", { name: "Workspace access" });
  // The session may open the dialog itself at any moment; never click behind it.
  await expect(async () => {
    if (!(await access.isVisible())) await openLab.click({ timeout: 2_000 });
    await expect(access).toBeVisible({ timeout: 1_000 });
  }).toPass({ timeout: 30_000 });
  try {
    await expect(form.or(unavailable)).toBeVisible({ timeout: 30_000 });
  } catch (error) {
    // Public lifecycle/resource facts only; preserve the original setup failure.
    const diagnostic = await page
      .evaluate(() => ({
        visibility: document.visibilityState,
        focused: document.hasFocus(),
        document: document.readyState,
        heading: document.querySelector(".sign-in-panel h2")?.textContent,
        resources: performance
          .getEntriesByType("resource")
          .filter(
            (entry) =>
              new URL(entry.name).pathname === "/api/v1/auth/me" ||
              new URL(entry.name).pathname.startsWith("/_next/"),
          )
          .slice(-40)
          .map((entry) => ({
            path: new URL(entry.name).pathname,
            duration: entry.duration,
            status: (
              entry as PerformanceResourceTiming & { responseStatus?: number }
            ).responseStatus,
          })),
      }))
      .catch(() => ({ unavailable: true }));
    console.log("setup_sign_in_state:", JSON.stringify(diagnostic));
    throw error;
  }
  if (await unavailable.isVisible()) {
    console.log("setup_session_read_unavailable: explicit Sign in");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
  }
  await expect(form).toBeVisible();
}

export async function actorFor(page: Page, role: string): Promise<Actor> {
  if (role !== "admin" && role !== "analyst" && role !== "viewer")
    throw new Error("Unsupported browser role");
  const provider = providers.get(page);
  if (!provider) throw new Error("Owned browser case fixture required");
  return provider(role);
}

export async function captureJson(
  page: Page,
  method: "GET" | "POST" | "PATCH",
  matches: (url: URL) => boolean,
  trigger: () => Promise<unknown>,
) {
  type Result = { status: number; body: unknown };
  let receive!: (value: Result) => void, fail!: (error: unknown) => void;
  const response = new Promise<Result>((resolve, reject) => {
    receive = resolve;
    fail = reject;
  });
  const capture = async (route: Route) => {
    if (route.request().method() !== method) return route.fallback();
    try {
      // Read before delivery so frame response disposal cannot lose test evidence.
      const upstream = await route.fetch({ maxRetries: 0, maxRedirects: 0 });
      const result = { status: upstream.status(), body: await upstream.json() };
      await route.fulfill({ response: upstream });
      receive(result);
    } catch (error) {
      fail(error);
      await route.abort().catch(() => undefined);
    }
  };
  await page.route(matches, capture);
  try {
    const [, result] = await Promise.all([trigger(), response]);
    return result;
  } finally {
    await page.unroute(matches, capture);
  }
}

/**
 * Axe samples computed colors. Wait for finite enter animations (fades, staggers) to finish
 * first, otherwise a loaded machine can sample text mid-fade and report false contrast.
 */
export async function settleAnimations(page: Page) {
  await page.evaluate(async () => {
    await Promise.all(
      document
        .getAnimations()
        .filter(
          (animation) =>
            animation.effect?.getComputedTiming().iterations !== Infinity,
        )
        .map((animation) => animation.finished.catch(() => undefined)),
    );
    await new Promise((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(resolve)),
    );
  });
}

export { expect };
export type { Page };
