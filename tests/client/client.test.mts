import assert from "node:assert/strict";
import test from "node:test";
import { ApiFailure, BrowserApi } from "../../apps/web/src/lib/api/client.ts";
import type { FailureCode } from "../../apps/web/src/lib/api/client.ts";
import {
  deferred,
  assistanceDraft,
  eventMetadata,
  devices,
  fakeFetch,
  id,
  json,
  login,
  loginArgs,
  logout,
  me,
  rotate,
  networkAlert,
  sensorAlert,
  monitoringSummary,
  observedPeers,
  workflowReceipt,
  session,
} from "./fixtures.mts";

const assistance =
  "investigation_assistance_api_v1_incidents__incident_id__assistance_post";

test("local assistance uses the current CSRF session and submits no evidence or provider", async () => {
  const fixture = assistanceDraft();
  const fake = fakeFetch((_, __, index) =>
    json(index === 0 ? session() : fixture),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(login, loginArgs());
  const result = await api.request(assistance, {
    path: { incident_id: id },
    query: { kind: "manual" },
  });
  assert.equal(result.analysis.mode, "deterministic");
  assert.equal(result.analysis.draft, fixture.analysis.draft);
  assert.equal(result.bundle.minimized_evidence.case.version, 1);
  assert.equal(
    fake.calls[1].url,
    `/api/v1/incidents/${id}/assistance?kind=manual`,
  );
  assert.equal(fake.calls[1].init.method, "POST");
  assert.equal(fake.calls[1].init.body, undefined);
  assert.equal(
    new Headers(fake.calls[1].init.headers).get("x-csrf-token"),
    session().csrf_token,
  );
});

test("assistance rejects submitted evidence, tenant or provider before dispatch", async () => {
  const fake = fakeFetch(() => json(session()));
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(login, loginArgs());
  for (const changes of [
    { body: { evidence: "untrusted" } },
    { query: { kind: "manual", tenant_id: id } },
    { query: { kind: "manual", provider: "unreviewed" } },
  ]) {
    await assert.rejects(
      api.request(assistance, {
        path: { incident_id: id },
        query: { kind: "manual" },
        ...changes,
      } as never),
      failure("invalid_request", "not_sent"),
    );
  }
  assert.equal(fake.calls.length, 1);
});

for (const changes of [
  { mode: "confirmed_compromise" },
  { reason: "invented_provider_reason" },
  { raw_notes: "untrusted narrative" },
]) {
  test("assistance rejects malformed response variants and extra narrative", async () => {
    const fixture = assistanceDraft();
    const fake = fakeFetch((_, __, index) =>
      json(
        index === 0
          ? session()
          : { ...fixture, analysis: { ...fixture.analysis, ...changes } },
      ),
    );
    const api = new BrowserApi({ fetch: fake.fetcher });
    await api.request(login, loginArgs());
    await assert.rejects(
      api.request(assistance, {
        path: { incident_id: id },
        query: { kind: "manual" },
      }),
      failure("invalid_response"),
    );
  });
}

function failure(code: FailureCode, outcome?: string) {
  return (error: unknown) => {
    assert.ok(error instanceof ApiFailure);
    assert.equal(error.code, code);
    if (outcome) assert.equal(error.outcome, outcome);
    return true;
  };
}

test("cookie/CSRF lifecycle stays in memory and transport options are fixed", async () => {
  const fake = fakeFetch((_, __, index) =>
    json(
      index === 0 ? session() : index === 1 ? session("b") : { status: "ok" },
    ),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  const logged = await api.request(login, loginArgs());
  assert.equal(logged.expires_at, "2026-11-05T12:00:00.123456Z");
  await api.request(rotate, {});
  await api.request(logout, {});
  assert.equal(
    new Headers(fake.calls[0].init.headers).get("X-CSRF-Token"),
    null,
  );
  assert.equal(
    new Headers(fake.calls[1].init.headers).get("X-CSRF-Token"),
    session().csrf_token,
  );
  assert.equal(
    new Headers(fake.calls[2].init.headers).get("X-CSRF-Token"),
    session("b").csrf_token,
  );
  for (const { url, init } of fake.calls) {
    assert.ok(url.startsWith("/api/v1/"));
    assert.equal(init.credentials, "same-origin");
    assert.equal(init.mode, "same-origin");
    assert.equal(init.cache, "no-store");
    assert.equal(init.redirect, "error");
    assert.equal(init.referrerPolicy, "no-referrer");
    assert.equal(new Headers(init.headers).get("authorization"), null);
    assert.equal(new Headers(init.headers).get("origin"), null); // Browser supplies protected Origin.
  }
  await assert.rejects(
    api.request(rotate, {}),
    failure("session_required", "not_sent"),
  );
  assert.equal(fake.calls.length, 3);
  assert.equal(JSON.stringify(api), "{}");
});

test("request paths and query are typed, validated and encoded", async () => {
  const fake = fakeFetch(() => json({ items: [], next_cursor: null }));
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(devices, {
    query: { limit: 1, after: id, include_archived: true },
  });
  assert.equal(
    fake.calls[0].url,
    `/api/v1/devices?limit=1&after=${id}&include_archived=true`,
  );
  for (const args of [
    { query: { limit: 101 } },
    { query: { limit: "1" } },
    { query: { tenant_id: id } },
    { body: { authorization: "untrusted" } },
  ]) {
    await assert.rejects(
      api.request(devices, args as never),
      failure("invalid_request", "not_sent"),
    );
  }
  await assert.rejects(
    api.request("device_detail_api_v1_devices__device_id__get", {
      path: { device_id: "https://untrusted.invalid/secret" },
    }),
    failure("invalid_request", "not_sent"),
  );
  await assert.rejects(
    api.request("heartbeat" as never, {} as never),
    failure("invalid_request", "not_sent"),
  );
  assert.equal(fake.calls.length, 1);
});

test("event time filters reject submicrosecond precision before sending", async () => {
  const fake = fakeFetch(() => json({ items: [], next_cursor: null }));
  const api = new BrowserApi({ fetch: fake.fetcher });
  await assert.rejects(
    api.request("events_api_v1_events_get", {
      query: { observed_from: "2026-11-05T00:00:00.1234567Z" },
    }),
    failure("invalid_request", "not_sent"),
  );
  assert.equal(fake.calls.length, 0);
});

for (const [status, code] of [
  [400, "invalid_request"],
  [401, "unauthenticated"],
  [403, "forbidden"],
  [404, "not_found"],
  [409, "conflict"],
  [413, "invalid_request"],
  [415, "invalid_request"],
  [422, "invalid_request"],
  [429, "rate_limited"],
  [500, "unavailable"],
  [503, "unavailable"],
  [408, "unavailable"],
] as const) {
  test(`HTTP ${status} returns a safe ${code} error and never retries`, async () => {
    const privateValue = randomSecret();
    const fake = fakeFetch(() =>
      json(
        { error: { message: privateValue } },
        {
          status,
          headers: { "X-Request-ID": id, "Retry-After": "7" },
        },
      ),
    );
    const api = new BrowserApi({ fetch: fake.fetcher });
    await assert.rejects(api.request(devices, {}), (error: unknown) => {
      assert.ok(error instanceof ApiFailure);
      assert.equal(error.code, code);
      assert.equal(error.requestId, id);
      assert.equal(error.retryAfterSeconds, status === 429 ? 7 : undefined);
      assert.ok(
        !JSON.stringify(error).includes(privateValue) &&
          !String(error).includes(privateValue),
      );
      return true;
    });
    assert.equal(fake.calls.length, 1);
  });
}

function randomSecret() {
  return loginArgs().body.password;
}

test("error headers are allowlisted and raw text is never propagated", async () => {
  const fake = fakeFetch(
    () =>
      new Response("<script>untrusted-private-text</script>", {
        status: 429,
        headers: {
          "X-Request-ID": "untrusted-private-text",
          "Retry-After": "99999999",
        },
      }),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  await assert.rejects(api.request(devices, {}), (error: unknown) => {
    assert.ok(error instanceof ApiFailure);
    assert.equal(error.requestId, undefined);
    assert.equal(error.retryAfterSeconds, undefined);
    assert.ok(!JSON.stringify(error).includes("untrusted-private-text"));
    return true;
  });
});

const invalidResponses: [string, () => Response][] = [
  ["missing field", () => json({ items: [] })],
  ["wrong shape", () => json({ items: "untrusted", next_cursor: null })],
  [
    "unexpected secret field",
    () =>
      json({
        items: [],
        next_cursor: null,
        password_hash: "untrusted", // pragma: allowlist secret -- rejected synthetic field
      }),
  ],
  [
    "HTML",
    () =>
      new Response("<script>untrusted</script>", {
        headers: { "Content-Type": "text/html" },
      }),
  ],
  [
    "wrong success status",
    () => json({ items: [], next_cursor: null }, { status: 201 }),
  ],
  [
    "malformed JSON",
    () =>
      new Response("{broken", {
        headers: { "Content-Type": "application/json" },
      }),
  ],
  [
    "invalid UTF8",
    () =>
      new Response(new Uint8Array([255]), {
        headers: { "Content-Type": "application/json" },
      }),
  ],
  [
    "oversized declared body",
    () => json({}, { headers: { "Content-Length": "1048577" } }),
  ],
  [
    "incorrect content length",
    () =>
      json(
        { items: [], next_cursor: null },
        { headers: { "Content-Length": "1" } },
      ),
  ],
  [
    "unsafe record key",
    () =>
      new Response('{"items":[],"next_cursor":null,"__proto__":{}}', {
        headers: { "Content-Type": "application/json" },
      }),
  ],
];
for (const [name, response] of invalidResponses) {
  test(`invalid success response: ${name}`, async () => {
    const fake = fakeFetch(response);
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(devices, {}),
      failure("invalid_response"),
    );
    assert.equal(fake.calls.length, 1);
  });
}

test("streaming limit cancels oversized bodies", async () => {
  let cancelled = false;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new Uint8Array(1_048_577));
    },
    cancel() {
      cancelled = true;
    },
  });
  const fake = fakeFetch(
    () =>
      new Response(stream, { headers: { "Content-Type": "application/json" } }),
  );
  await assert.rejects(
    new BrowserApi({ fetch: fake.fetcher }).request(devices, {}),
    failure("invalid_response"),
  );
  assert.equal(cancelled, true);
});

for (const malformed of [
  { ...session(), csrf_token: "invalid" },
  { ...session(), user: { ...session().user, role: "superuser" } },
  { ...session(), user: { ...session().user, version: 9_007_199_254_740_992 } },
  { ...session(), expires_at: "2026-11-05T12:00:00" },
]) {
  test("invalid session response never enables mutations", async () => {
    const fake = fakeFetch(() => json(malformed));
    const api = new BrowserApi({ fetch: fake.fetcher });
    await assert.rejects(api.request(me, {}), failure("invalid_response"));
    await assert.rejects(
      api.request(rotate, {}),
      failure("session_required", "not_sent"),
    );
    assert.equal(fake.calls.length, 1);
  });
}

test("network loss and timeout distinguish unknown mutation outcome without retry", async () => {
  for (const kind of ["network", "timeout"] as const) {
    const fake = fakeFetch(() =>
      kind === "network"
        ? Promise.reject(new Error(randomSecret()))
        : new Promise(() => {}),
    );
    const api = new BrowserApi({ fetch: fake.fetcher, timeoutMs: 10 });
    await assert.rejects(
      api.request(login, loginArgs()),
      failure(kind, "unknown"),
    );
    assert.equal(fake.calls.length, 1);
    await assert.rejects(
      api.request(rotate, {}),
      failure("session_required", "not_sent"),
    );
  }
});

test("deadline covers response streaming and cancels it", async () => {
  let cancelled = false;
  const fake = fakeFetch(
    () =>
      new Response(
        new ReadableStream({
          cancel() {
            cancelled = true;
          },
        }),
        {
          headers: { "Content-Type": "application/json" },
        },
      ),
  );
  await assert.rejects(
    new BrowserApi({ fetch: fake.fetcher, timeoutMs: 10 }).request(devices, {}),
    failure("timeout"),
  );
  assert.equal(cancelled, true);
});

test("abort before send and after mutation send have distinct outcomes", async () => {
  const fake = fakeFetch(() => new Promise(() => {}));
  const api = new BrowserApi({ fetch: fake.fetcher });
  const first = new AbortController();
  first.abort();
  await assert.rejects(
    api.request(login, loginArgs(), { signal: first.signal }),
    failure("aborted", "not_sent"),
  );
  assert.equal(fake.calls.length, 0);
  const second = new AbortController();
  const pending = api.request(login, loginArgs(), { signal: second.signal });
  const checked = assert.rejects(pending, failure("aborted", "unknown"));
  second.abort();
  await checked;
  assert.equal(fake.calls.length, 1);
});

test("session changes reject stale data and stale 401 cannot clear new CSRF", async () => {
  const old = deferred<Response>();
  const fake = fakeFetch((_, __, index) =>
    index === 0 ? old.promise : json(session("b")),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  const stale = assert.rejects(
    api.request(devices, {}),
    failure("session_changed"),
  );
  await api.request(me, {});
  await stale;
  old.resolve(json({}, { status: 401 }));
  await api.request(rotate, {});
  assert.equal(
    new Headers(fake.calls[2].init.headers).get("x-csrf-token"),
    session("b").csrf_token,
  );
});

test("concurrent session changes are refused and 401 clears memory", async () => {
  const pending = deferred<Response>();
  const fake = fakeFetch((_, __, index) =>
    index === 0 ? pending.promise : json({}, { status: 401 }),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  const first = api.request(me, {});
  await assert.rejects(
    api.request(login, loginArgs()),
    failure("session_busy", "not_sent"),
  );
  await assert.rejects(
    api.request(devices, {}),
    failure("session_busy", "not_sent"),
  );
  pending.resolve(json(session()));
  await first;
  await assert.rejects(api.request(devices, {}), failure("unauthenticated"));
  await assert.rejects(
    api.request(rotate, {}),
    failure("session_required", "not_sent"),
  );
  assert.equal(fake.calls.length, 2);
});

test("forgetting a session cancels a sent mutation without claiming rollback", async () => {
  const fake = fakeFetch((_, __, index) =>
    index === 0 ? json(session()) : new Promise(() => {}),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(me, {});
  const pending = assert.rejects(
    api.request(rotate, {}),
    failure("session_changed", "unknown"),
  );
  api.forgetSession();
  await pending;
  assert.equal(fake.calls.length, 2);
});

test("client instances do not share CSRF or credentials", async () => {
  const fake = fakeFetch(() => json(session()));
  const first = new BrowserApi({ fetch: fake.fetcher });
  const second = new BrowserApi({ fetch: fake.fetcher });
  await first.request(me, {});
  await assert.rejects(
    second.request(rotate, {}),
    failure("session_required", "not_sent"),
  );
  assert.equal(fake.calls.length, 1);
});

for (const response of [
  () => json({}, { status: 503 }),
  () => json({}, { status: 408 }),
  () => json({ user: "broken" }),
]) {
  test("sent mutation error is unknown until server state is refreshed", async () => {
    const fake = fakeFetch(response);
    const api = new BrowserApi({ fetch: fake.fetcher });
    await assert.rejects(api.request(login, loginArgs()), (error: unknown) => {
      assert.ok(error instanceof ApiFailure && error.outcome === "unknown");
      return true;
    });
    assert.equal(fake.calls.length, 1);
    await assert.rejects(
      api.request(rotate, {}),
      failure("session_required", "not_sent"),
    );
  });
}

test("a synchronous abort still observes and redacts the rejected fetch promise", async () => {
  const abort = new AbortController();
  const fake = fakeFetch(() => {
    abort.abort();
    return Promise.reject(new Error(randomSecret()));
  });
  await assert.rejects(
    new BrowserApi({ fetch: fake.fetcher }).request(login, loginArgs(), {
      signal: abort.signal,
    }),
    failure("aborted", "unknown"),
  );
});

test("normalized metadata preserves int64 counters, decimals and distinct precise timestamps", async () => {
  const expected = eventMetadata();
  const fake = fakeFetch((_, __, index) =>
    json(index === 0 ? session() : expected),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(me, {});
  const result = await api.request(
    "event_detail_api_v1_events__event_id__get",
    { path: { event_id: id } },
  );
  assert.deepEqual(result, expected);
  assert.equal(result.origin_bytes, "9223372036854775807");
  assert.notEqual(result.observed_at, result.received_at);
  assert.equal(
    new Headers(fake.calls[1].init.headers).get("x-csrf-token"),
    null,
  );
});

for (const invalid of [
  { ...eventMetadata(), origin_bytes: Number("9223372036854775807") },
  { ...eventMetadata(), accepted_credential_id: id },
]) {
  test("metadata transport rejects rounded counters and unreviewed credential fields", async () => {
    const fake = fakeFetch(() => json(invalid));
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(
        "event_detail_api_v1_events__event_id__get",
        { path: { event_id: id } },
      ),
      failure("invalid_response"),
    );
  });
}

test("event query encodes exact source times and refuses a tenant override before transport", async () => {
  const fake = fakeFetch(() => json({ items: [], next_cursor: null }));
  const api = new BrowserApi({ fetch: fake.fetcher });
  const at = "2026-11-05T00:00:00.123456Z";
  await api.request("events_api_v1_events_get", {
    query: { observed_from: at, limit: 100 },
  });
  assert.equal(
    new URL(fake.calls[0].url, "http://localhost").searchParams.get(
      "observed_from",
    ),
    at,
  );
  const unexpected = { query: { tenant_id: id } };
  await assert.rejects(
    async () => {
      // @ts-expect-error Tenant authority is not an event filter.
      await api.request("events_api_v1_events_get", unexpected);
    },
    failure("invalid_request", "not_sent"),
  );
  assert.equal(fake.calls.length, 1);
});

test("typed investigation responses keep equal IDs separate and preserve receipt precision", async () => {
  const network = networkAlert(),
    sensor = sensorAlert();
  const fake = fakeFetch((_, __, index) => json(index ? sensor : network));
  const api = new BrowserApi({ fetch: fake.fetcher });
  const first = await api.request("alert_detail_api_v1_alerts__alert_id__get", {
    path: { alert_id: id },
    query: { kind: "network" },
  });
  const second = await api.request(
    "alert_detail_api_v1_alerts__alert_id__get",
    {
      path: { alert_id: id },
      query: { kind: "sensor" },
    },
  );
  assert.equal(first.id, second.id);
  assert.equal(first.kind, "network");
  assert.equal(second.kind, "sensor");
  assert.ok(second.kind === "sensor");
  assert.equal(second.episode.recovery_sequence, "9223372036854775807");
  assert.equal(
    new Headers(fake.calls[1].init.headers).get("x-csrf-token"),
    null,
  );
});

for (const invalid of [
  { ...networkAlert(), kind: undefined },
  { ...networkAlert(), kind: "sensor" },
  { ...sensorAlert(), device_id: id },
  {
    ...sensorAlert(),
    episode: {
      ...sensorAlert().episode,
      recovery_sequence: Number("9223372036854775807"),
    },
  },
  { ...networkAlert(), accepted_credential_id: id },
]) {
  test("strict investigation unions reject missing/wrong kinds, mixed records, rounded sequences and secrets", async () => {
    const fake = fakeFetch(() => json(invalid));
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(
        "alert_detail_api_v1_alerts__alert_id__get",
        { path: { alert_id: id }, query: { kind: "network" } },
      ),
      failure("invalid_response"),
    );
  });
}

test("typed detail requires an explicit kind before transport", async () => {
  const fake = fakeFetch(() => json(networkAlert()));
  await assert.rejects(
    async () => {
      await new BrowserApi({ fetch: fake.fetcher }).request(
        "alert_detail_api_v1_alerts__alert_id__get",
        // @ts-expect-error Kind is required for a typed investigation reference.
        { path: { alert_id: id } },
      );
    },
    failure("invalid_request", "not_sent"),
  );
  assert.equal(fake.calls.length, 0);
});

test("human mutation sends its stable operation UUID and CSRF proof and returns an acknowledgement", async () => {
  const fake = fakeFetch((_, __, index) =>
    json(index ? workflowReceipt() : session()),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(me, {});
  const result = await api.request("create_incident_api_v1_incidents_post", {
    body: {
      operation_id: id,
      title: "Synthetic case",
      summary: "Human review of synthetic evidence",
    },
  });
  assert.deepEqual(result, workflowReceipt());
  assert.equal(JSON.parse(fake.calls[1].init.body as string).operation_id, id);
  assert.equal(
    new Headers(fake.calls[1].init.headers).get("x-csrf-token"),
    session().csrf_token,
  );
});

for (const invalid of [
  { ...workflowReceipt(), kind: "device" },
  { ...workflowReceipt(), resulting_version: 2 ** 31 },
  { ...workflowReceipt(), credential_hash: id },
]) {
  test("human acknowledgement rejects invalid kinds, versions and unreviewed secrets", async () => {
    const fake = fakeFetch((_, __, index) => json(index ? invalid : session()));
    const api = new BrowserApi({ fetch: fake.fetcher });
    await api.request(me, {});
    await assert.rejects(
      api.request("create_incident_api_v1_incidents_post", {
        body: {
          operation_id: id,
          title: "Synthetic case",
          summary: "Human review of synthetic evidence",
        },
      }),
      failure("invalid_response", "unknown"),
    );
  });
}

test("human creation rejects a tenant override before transport", async () => {
  const fake = fakeFetch(() => json(session()));
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request(me, {});
  const payload = {
    body: {
      operation_id: id,
      title: "Synthetic case",
      summary: "Human review of synthetic evidence",
      tenant_id: id,
    },
  };
  await assert.rejects(
    api.request("create_incident_api_v1_incidents_post", payload),
    failure("invalid_request", "not_sent"),
  );
  assert.equal(fake.calls.length, 1);
});

test("selected monitoring retains exact counts, null unknowns and IPv6 endpoint keys", async () => {
  const fake = fakeFetch((_, __, index) =>
    json(index ? observedPeers() : monitoringSummary()),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  const summary = await api.request(
    "monitoring_summary_api_v1_dashboard_summary_get",
    {},
  );
  assert.equal(summary.events.retained, "9223372036854775807");
  assert.equal(summary.sensors.latest_received_at, null);
  assert.equal(summary.coverage_status, "unverified");
  const peers = await api.request(
    "observed_peers_api_v1_devices__device_id__peers_get",
    {
      path: { device_id: id },
      query: { capture_segment_id: id, limit: 1 },
    },
  );
  assert.equal(peers.items[0].responder_ip, "2001:db8::20");
  assert.equal(peers.items[0].responder_port, 0);
  assert.equal(peers.items[0].service, null);
  assert.equal(
    new Headers(fake.calls[1].init.headers).has("X-CSRF-Token"),
    false,
  );
});

for (const invalid of [
  { ...monitoringSummary(), coverage_status: "verified" },
  {
    ...monitoringSummary(),
    events: {
      ...monitoringSummary().events,
      retained: "92233720368547758070",
    },
  },
  {
    ...monitoringSummary(),
    sensors: { ...monitoringSummary().sensors, recent_contact: 0 },
  },
  {
    ...monitoringSummary(),
    inventory: { ...monitoringSummary().inventory, tenant_id: id },
  },
]) {
  test("monitoring responses reject unreviewed fields, rounded counts and invented coverage", async () => {
    const fake = fakeFetch(() => json(invalid));
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(
        "monitoring_summary_api_v1_dashboard_summary_get",
        {},
      ),
      failure("invalid_response"),
    );
  });
}

for (const extra of [
  { service: "https" },
  { origin_bytes: "0" },
  { accepted_credential_id: id },
]) {
  test("observed peers reject inferred service, raw counters and credential fields", async () => {
    const page = observedPeers();
    const fake = fakeFetch(() =>
      json({ ...page, items: [{ ...page.items[0], ...extra }] }),
    );
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(
        "observed_peers_api_v1_devices__device_id__peers_get",
        { path: { device_id: id } },
      ),
      failure("invalid_response"),
    );
  });
}

test("port filters accept both bounds and reject coercion before any transport", async () => {
  const fake = fakeFetch(() => json({ items: [], next_cursor: null }));
  const api = new BrowserApi({ fetch: fake.fetcher });
  await api.request("events_api_v1_events_get", {
    query: { origin_port: 0, responder_port: 65535 },
  });
  assert.equal(
    new URL(
      fake.calls[0].url,
      "https://mediguard.example.test",
    ).searchParams.get("origin_port"),
    "0",
  );
  for (const value of [-1, 65536, 1.5, "1", true]) {
    const args = { query: { responder_port: value } };
    await assert.rejects(
      api.request(
        "events_api_v1_events_get",
        // @ts-expect-error Deliberate untrusted values for runtime validation.
        args,
      ),
      failure("invalid_request", "not_sent"),
    );
  }
  assert.equal(fake.calls.length, 1);
});

function auditEvent() {
  return {
    id,
    tenant_id: id,
    sequence: "9007199254741009",
    encoding_version: 1,
    actor_type: "system",
    actor_id: null,
    action: "tenant.created",
    resource_type: "tenant",
    resource_id: id,
    occurred_at: "2026-11-09T00:00:00.123456Z",
    request_id: id,
    metadata: {
      outcome: "success",
      fields_changed: [],
      reason_code: "synthetic_test",
    },
    previous_hash: "0".repeat(64),
    entry_hash: "a".repeat(64),
  };
}
function auditVerification() {
  return {
    status: "verified",
    failure_code: null,
    tenant_id: id,
    checked_at: "2026-11-09T00:00:00.123456Z",
    checked_count: 1,
    max_entries: 10000,
    head_sequence: "1",
    head_hash: "a".repeat(64),
    assurance: "local_chain_only",
    anchor_status: {
      state: "none",
      anchor_count: 0,
      anchored_sequence: null,
      anchored_at: null,
      retain_until: null,
      events_since_anchor: null,
      custody: "local_lab_not_independent",
    },
  };
}

test("audit reads retain exact sequence text, minimized metadata and scoped query encoding", async () => {
  const row = auditEvent();
  const fake = fakeFetch((_, __, index) =>
    json(index ? row : { items: [row], next_cursor: null }),
  );
  const api = new BrowserApi({ fetch: fake.fetcher });
  const page = await api.request("audit_events_api_v1_audit_events_get", {
    query: {
      limit: 1,
      action: "tenant.created",
      resource_type: "tenant",
      resource_id: id,
      actor_id: id,
    },
  });
  const detail = await api.request(
    "audit_event_detail_api_v1_audit_events__event_id__get",
    {
      path: { event_id: id },
    },
  );
  assert.equal(page.items[0].sequence, "9007199254741009");
  assert.equal(detail.sequence, row.sequence);
  assert.equal(detail.occurred_at, row.occurred_at);
  assert.deepEqual(detail.metadata, row.metadata);
  assert.equal(
    new URL(
      fake.calls[0].url,
      "https://mediguard.example.test",
    ).searchParams.get("actor_id"),
    id,
  );
  assert.equal(
    new Headers(fake.calls[0].init.headers).has("X-CSRF-Token"),
    false,
  );
});

for (const response of [
  auditVerification(),
  {
    ...auditVerification(),
    status: "invalid",
    failure_code: "hash_mismatch",
    checked_count: 0,
  },
  {
    ...auditVerification(),
    status: "incomplete",
    failure_code: "verification_limit",
    checked_count: 0,
    head_sequence: "9223372036854775807",
  },
]) {
  test("audit verification keeps verified, invalid and incomplete results distinct", async () => {
    const api = new BrowserApi({
      fetch: fakeFetch(() => json(response)).fetcher,
    });
    const result = await api.request(
      "audit_verification_api_v1_audit_verify_get",
      {},
    );
    assert.equal(result.status, response.status);
    assert.equal(result.head_sequence, response.head_sequence);
    assert.equal(result.failure_code, response.failure_code);
    assert.equal(result.assurance, "local_chain_only");
  });
}

for (const metadata of [
  { fields_changed: [], reason_code: "synthetic_test" },
  { outcome: "success", reason_code: "synthetic_test" },
  { outcome: "success", fields_changed: [] },
  { ...auditEvent().metadata, raw_request: "untrusted-private-metadata" },
]) {
  test("audit records reject missing minimized facts and raw request metadata", async () => {
    const fake = fakeFetch(() => json({ ...auditEvent(), metadata }));
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(
        "audit_event_detail_api_v1_audit_events__event_id__get",
        { path: { event_id: id } },
      ),
      failure("invalid_response"),
    );
  });
}

for (const changes of [
  { status: "verified", failure_code: "hash_mismatch" },
  { status: "invalid", failure_code: "verification_limit" },
  { status: "incomplete", failure_code: null },
  { status: "tamper_proof" },
  { head_sequence: 9007199254741009 },
  { head_hash: null },
  { assurance: "independently_anchored" },
  { raw_request: "untrusted-private-metadata" },
]) {
  test("audit verification rejects contradictory variants, rounded positions and stronger assurance", async () => {
    const fake = fakeFetch(() => json({ ...auditVerification(), ...changes }));
    await assert.rejects(
      new BrowserApi({ fetch: fake.fetcher }).request(
        "audit_verification_api_v1_audit_verify_get",
        {},
      ),
      failure("invalid_response"),
    );
  });
}

test("audit request bounds and closed scope reject before transport", async () => {
  const fake = fakeFetch(() => json(auditVerification()));
  const api = new BrowserApi({ fetch: fake.fetcher });
  for (const value of [0, 10001, 1.5, true, "1"]) {
    await assert.rejects(
      api.request("audit_verification_api_v1_audit_verify_get", {
        // @ts-expect-error Deliberate untrusted verification bound.
        query: { max_entries: value },
      }),
      failure("invalid_request", "not_sent"),
    );
  }
  const args = { query: { limit: 1, tenant_id: id } };
  await assert.rejects(
    api.request("audit_events_api_v1_audit_events_get", args),
    failure("invalid_request", "not_sent"),
  );
  assert.equal(fake.calls.length, 0);
});
