import { expect, test, type Page } from "@playwright/test";
import { build } from "esbuild";
import { createServer, type Server } from "node:http";
import { gzipSync } from "node:zlib";
import { loginArgs, session } from "../client/fixtures.mts";

declare global {
  interface Window {
    MediGuardContract: typeof import("../../apps/web/src/lib/api/client.ts");
  }
}

const bundled = build({
  entryPoints: ["apps/web/src/lib/api/client.ts"],
  bundle: true,
  write: false,
  format: "iife",
  globalName: "MediGuardContract",
  platform: "browser",
  target: "es2022",
  minify: true,
}).then((result) => result.outputFiles[0].text);
const ownedServers = new Set<Server>();
test.afterEach(async () => {
  for (const server of ownedServers) {
    const closed = new Promise<void>((resolve) =>
      server.close(() => resolve()),
    );
    server.closeAllConnections();
    await closed;
  }
  ownedServers.clear();
});

async function harness(page: Page) {
  await page.route("**/__contract_client.js", async (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: await bundled,
    }),
  );
  await page.route("**/contract-harness", (route) =>
    route.fulfill({
      contentType: "text/html",
      headers: {
        "Content-Security-Policy":
          "default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'",
      },
      body: '<!doctype html><html lang="en"><title>Transport contract harness</title><h1>Synthetic transport test</h1><script src="/__contract_client.js"></script></html>',
    }),
  );
  await page.goto("/contract-harness");
  await expect
    .poll(() =>
      page.evaluate(() => typeof window.MediGuardContract?.BrowserApi),
    )
    .toBe("function");
}

test("native browser cookie, Origin, CSRF and compressed response under strict CSP", async ({
  page,
  context,
}) => {
  const requests: {
    path: string;
    headers: Record<string, string | string[] | undefined>;
  }[] = [];
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const active = session();
  const script = await bundled;
  const server = createServer((request, response) => {
    const path = request.url ?? "/";
    request.resume();
    if (path === "/__contract_client.js") {
      response.writeHead(200, { "Content-Type": "application/javascript" });
      response.end(script);
      return;
    }
    if (path === "/contract-harness") {
      response.writeHead(200, {
        "Content-Type": "text/html",
        "Content-Security-Policy":
          "default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'",
      });
      response.end(
        '<!doctype html><html lang="en"><title>Transport contract harness</title><h1>Synthetic transport test</h1><script src="/__contract_client.js"></script></html>',
      );
      return;
    }
    requests.push({ path, headers: request.headers });
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
    };
    let body: string | Buffer;
    if (path === "/api/v1/auth/login") {
      headers["Set-Cookie"] =
        "mediguard_session=fixture-only-no-authority; Path=/; HttpOnly; SameSite=Lax";
      body = JSON.stringify(active);
    } else if (path === "/api/v1/devices") {
      body = gzipSync(JSON.stringify({ items: [], next_cursor: null }));
      headers["Content-Encoding"] = "gzip";
      headers["Content-Length"] = String(body.byteLength);
    } else if (path === "/api/v1/auth/rotate-session") {
      body = JSON.stringify(active);
    } else if (path === "/api/v1/auth/logout") {
      headers["Set-Cookie"] =
        "mediguard_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0";
      body = JSON.stringify({ status: "ok" });
    } else {
      response.writeHead(404);
      response.end();
      return;
    }
    response.writeHead(200, headers);
    response.end(body);
  });
  ownedServers.add(server);
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  if (!address || typeof address === "string")
    throw new Error("test_server_unavailable");
  const origin = `http://127.0.0.1:${address.port}`;
  await page.goto(origin + "/contract-harness");
  const observed = await page.evaluate(
    async ({ args }) => {
      const api = new window.MediGuardContract.BrowserApi();
      await api.request("login_route_api_v1_auth_login_post", args);
      const hiddenCookie = !document.cookie.includes("mediguard_session");
      const result = await api.request("devices_api_v1_devices_get", {});
      await api.request("rotate_route_api_v1_auth_rotate_session_post", {});
      await api.request("logout_route_api_v1_auth_logout_post", {});
      return {
        hiddenCookie,
        emptyPage: result.items.length === 0,
        storage: [localStorage.length, sessionStorage.length],
        memory: JSON.stringify(api),
      };
    },
    { args: loginArgs() },
  );
  expect(observed).toEqual({
    hiddenCookie: true,
    emptyPage: true,
    storage: [0, 0],
    memory: "{}",
  });
  expect(await context.cookies()).toEqual([]);
  expect(requests).toHaveLength(4);
  for (const request of requests.filter((entry) =>
    entry.path.startsWith("/api/v1/auth/"),
  )) {
    expect(request.headers.origin).toBe(origin);
    expect(request.headers.authorization).toBeUndefined();
    if (request.path !== "/api/v1/auth/login") {
      expect(request.headers["x-csrf-token"]).toBe(active.csrf_token);
      expect(request.headers.cookie).toContain(
        "mediguard_session=fixture-only-no-authority",
      );
    }
  }
  expect(errors).toEqual([]);
});

test("malformed browser response cannot establish session or expose raw error text", async ({
  page,
}) => {
  await page.route("**/api/v1/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ...session(),
        csrf_token: "<script>untrusted-private-text</script>",
      }),
    }),
  );
  await harness(page);
  const observed = await page.evaluate(async () => {
    const api = new window.MediGuardContract.BrowserApi();
    let first = "",
      second = "";
    try {
      await api.request("me_api_v1_auth_me_get", {});
    } catch (error) {
      if (error instanceof window.MediGuardContract.ApiFailure)
        first = error.code + String(error);
    }
    try {
      await api.request("rotate_route_api_v1_auth_rotate_session_post", {});
    } catch (error) {
      if (error instanceof window.MediGuardContract.ApiFailure)
        second = error.code;
    }
    return { first, second, memory: JSON.stringify(api) };
  });
  expect(observed.first).toContain("invalid_response");
  expect(observed.first).not.toContain("untrusted-private-text");
  expect(observed.second).toBe("session_required");
  expect(observed.memory).toBe("{}");
});
