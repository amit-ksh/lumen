import assert from "node:assert/strict";
import test, { afterEach } from "node:test";
import { BrowserApi, ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import { SessionController } from "../../apps/web/src/lib/session.ts";
import {
  deferred,
  devices,
  fakeFetch,
  json,
  loginArgs,
  session,
} from "./fixtures.mts";

const controllers = new Set<SessionController>();
afterEach(() => {
  for (const controller of controllers) controller.destroy();
  controllers.clear();
});
function ready() {
  return {
    ...session(),
    expires_at: new Date(Date.now() + 60_000).toISOString(),
  };
}
function create(respond: Parameters<typeof fakeFetch>[0]) {
  const fake = fakeFetch(respond);
  const controller = new SessionController(
    new BrowserApi({ fetch: fake.fetcher }),
  );
  controllers.add(controller);
  return { controller, fake };
}
test("session restoration holds only current identity and expiry", async () => {
  const value = ready();
  const { controller } = create(() => json(value));
  assert.equal(controller.getSnapshot().status, "checking");
  await controller.refresh();
  assert.equal(controller.getSnapshot().status, "ready");
  assert.equal(controller.getSnapshot().user?.role, "admin");
  assert.ok(
    !JSON.stringify(controller.getSnapshot()).includes(value.csrf_token),
  );
});
test("auth transition clears resource cache before waiting for a response", async () => {
  const pending = deferred<Response>();
  const { controller } = create((_, __, index) =>
    index === 0 ? json(ready()) : pending.promise,
  );
  await controller.refresh();
  controller.queries.setQueryData(["old-resource"], {
    name: "fictional private record",
  });
  assert.equal(controller.queries.getQueryCache().getAll().length, 1);
  const restore = controller.refresh();
  assert.equal(controller.getSnapshot().status, "checking");
  assert.equal(controller.getSnapshot().user, undefined);
  assert.equal(controller.queries.getQueryCache().getAll().length, 0);
  pending.resolve(json(ready()));
  await restore;
});
test("late old-identity data is rejected during revalidation", async () => {
  const old = deferred<Response>();
  const { controller } = create((url, _, index) =>
    index === 0
      ? json(ready())
      : url.includes("devices")
        ? old.promise
        : json(ready()),
  );
  await controller.refresh();
  const stale = assert.rejects(controller.request(devices, {}), ApiFailure);
  await controller.refresh();
  old.resolve(json({ items: [], next_cursor: null }));
  await stale;
  assert.equal(controller.getSnapshot().status, "ready");
});
test("current 401 removes identity and private query data", async () => {
  const { controller } = create((_, __, index) =>
    index === 0 ? json(ready()) : json({}, { status: 401 }),
  );
  await controller.refresh();
  controller.queries.setQueryData(["private"], "fictional record");
  await assert.rejects(controller.request(devices, {}), ApiFailure);
  assert.equal(controller.getSnapshot().status, "anonymous");
  assert.equal(controller.getSnapshot().user, undefined);
  assert.equal(controller.queries.getQueryCache().getAll().length, 0);
});
test("uncertain sign-out hides private state without claiming server logout", async () => {
  const { controller } = create((_, __, index) =>
    index === 0 ? json(ready()) : Promise.reject(new Error("untrusted")),
  );
  await controller.refresh();
  await controller.logout();
  assert.equal(controller.getSnapshot().status, "unavailable");
  assert.match(controller.getSnapshot().message!, /could not be confirmed/);
  assert.equal(controller.getSnapshot().user, undefined);
});
test("login and logout publish only invalidation phases and a nonce", async () => {
  const { controller } = create((_, __, index) =>
    json(index === 0 ? ready() : { status: "ok" }),
  );
  const messages: string[] = [];
  controller.setNotifier((phase, id) => {
    assert.match(id, /^[a-f0-9-]{36}$/);
    messages.push(phase);
  });
  await controller.login(loginArgs().body);
  await controller.logout();
  assert.deepEqual(messages, ["begin", "settled", "begin", "settled"]);
  assert.equal(controller.getSnapshot().status, "anonymous");
});
test("suspended restore cannot expose its late identity", async () => {
  const pending = deferred<Response>();
  const { controller } = create(() => pending.promise);
  const restore = controller.refresh();
  controller.suspend();
  pending.resolve(json(ready()));
  await restore;
  assert.equal(controller.getSnapshot().status, "checking");
  assert.equal(controller.getSnapshot().user, undefined);
});

test("queued restoration rechecks foreground/transition permission after pending auth settles", async () => {
  const pending = deferred<Response>();
  let requests = 0,
    allowed = true;
  const { controller } = create(() => {
    requests++;
    return requests === 1 ? pending.promise : json(ready());
  });
  controller.setRestoreGuard(() => allowed);
  const first = controller.refresh();
  controller.suspend();
  const queued = controller.refresh();
  allowed = false;
  pending.resolve(json(ready()));
  await Promise.all([first, queued]);
  assert.equal(requests, 1);
  assert.equal(controller.getSnapshot().status, "checking");
  assert.equal(controller.getSnapshot().user, undefined);
  allowed = true;
  await controller.refresh();
  assert.equal(requests, 2);
  assert.equal(controller.getSnapshot().status, "ready");
});

test("a 403 on sign-in or session check means a suspended tenant and exposes nothing", async () => {
  const { controller } = create((_, __, index) =>
    index === 0
      ? json(ready())
      : json(
          { error: { code: "tenant_suspended", message: "x" } },
          { status: 403 },
        ),
  );
  await controller.refresh();
  controller.queries.setQueryData(["old-resource"], {
    name: "fictional record",
  });
  await controller.login(loginArgs().body);
  const state = controller.getSnapshot();
  assert.equal(state.status, "suspended");
  assert.equal(state.user, undefined);
  assert.match(state.message!, /suspended/);
  assert.equal(controller.queries.getQueryCache().getAll().length, 0);
  await controller.refresh();
  assert.equal(controller.getSnapshot().status, "suspended");
  controller.showSignIn();
  assert.equal(controller.getSnapshot().status, "anonymous");
});
test("a 403 on sign-out is not reported as suspension", async () => {
  const { controller } = create((_, __, index) =>
    index === 0 ? json(ready()) : json({}, { status: 403 }),
  );
  await controller.refresh();
  await controller.logout();
  assert.equal(controller.getSnapshot().status, "unavailable");
});
