import {
  test as base,
  expect,
  request,
  type APIRequestContext,
  type Page,
} from "@playwright/test";
import { readFileSync } from "node:fs";
import type { Outputs } from "../../apps/web/src/lib/api/client.ts";

type Role = "admin" | "analyst" | "viewer";
type Actor = { username: string; password: string };
type Authority = { client: APIRequestContext; csrf: string };
type WorkerFixtures = {
  authority: Authority;
  mappingDevice: Outputs["device_detail_api_v1_devices__device_id__get"];
};
type CaseFixtures = { isolatedActors: void };
const accounts = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string; authorities: Record<string, Actor> };
const origin = "http://127.0.0.1:3100";
const providers = new WeakMap<Page, (role: Role) => Promise<Actor>>();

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
        const login = await client.post("/api/v1/auth/login", {
          headers: { Origin: origin },
          data: { tenant_slug: accounts.workspace, ...actor },
        });
        expect(login.status()).toBe(200);
        const session = await login.json();
        await use({ client, csrf: session.csrf_token });
      } finally {
        await client.dispose();
      }
    },
    { scope: "worker" },
  ],
  isolatedActors: [
    async ({ page, authority }, use) => {
      const actors = new Map<Role, Actor>();
      providers.set(page, async (role) => {
        const existing = actors.get(role);
        if (existing) return existing;
        const actor = {
          username: "e2e-" + crypto.randomUUID(),
          password: crypto.randomUUID(),
        };
        const created = await authority.client.post("/api/v1/users", {
          headers: { Origin: origin, "X-CSRF-Token": authority.csrf },
          data: { ...actor, role, display_name: "Fictional case " + role },
        });
        expect(created.status()).toBe(201);
        actors.set(role, actor);
        return actor;
      });
      try {
        await use();
      } finally {
        providers.delete(page);
      }
    },
    { auto: true },
  ],
});

export async function actorFor(page: Page, role: string): Promise<Actor> {
  if (role !== "admin" && role !== "analyst" && role !== "viewer")
    throw new Error("Unsupported browser role");
  const provider = providers.get(page);
  if (!provider) throw new Error("Owned browser case fixture required");
  return provider(role);
}

export { expect };
export type { Page };
