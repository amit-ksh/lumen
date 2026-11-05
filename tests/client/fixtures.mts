import { randomBytes } from "node:crypto";
import type { components } from "../../apps/web/src/lib/api/generated/schema.d.ts";

export const id = "9f0c2d74-289b-4a47-b175-e4c90cc5b270";
export const login = "login_route_api_v1_auth_login_post";
export const me = "me_api_v1_auth_me_get";
export const rotate = "rotate_route_api_v1_auth_rotate_session_post";
export const logout = "logout_route_api_v1_auth_logout_post";
export const devices = "devices_api_v1_devices_get";

export function session(letter = "a"): components["schemas"]["SessionView"] {
  return {
    user: {
      id,
      tenant_id: id,
      username: "admin",
      display_name: "Fictional admin",
      role: "admin",
      active: true,
      version: 1,
    },
    csrf_token: "v1." + letter.repeat(43),
    expires_at: "2026-11-05T12:00:00.123456Z",
  };
}
export function loginArgs() {
  return {
    body: {
      tenant_slug: "synthetic-lab",
      username: "admin",
      password: randomBytes(24).toString("base64url"),
    },
  };
}
export function json(value: unknown, init: ResponseInit = {}) {
  return new Response(JSON.stringify(value), {
    status: 200,
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
  });
}
export function fakeFetch(
  respond: (
    url: string,
    init: RequestInit,
    index: number,
  ) => Response | Promise<Response>,
) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetcher: typeof fetch = async (input, init = {}) => {
    const url = String(input);
    calls.push({ url, init });
    return respond(url, init, calls.length - 1);
  };
  return { calls, fetcher };
}
export function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}
