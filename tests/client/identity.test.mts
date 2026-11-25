import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import type {
  SessionController,
  SessionState,
} from "../../apps/web/src/lib/session.ts";
import {
  checkedDeviceDetail,
  checkedDevicePage,
  deviceOptionLabel,
  type DeviceRead,
} from "../../apps/web/src/components/device-read.ts";
import { ConfigurationValidation } from "../../apps/web/src/components/configuration-values.ts";
import {
  buildMappingIntent,
  buildSegmentIntent,
  mappingDraft,
  sendMappingIntent,
  sendSegmentIntent,
  type Device,
  type Mapping,
  type MappingDraft,
  type MappingRevision,
  type Segment,
} from "../../apps/web/src/components/identity-draft.ts";

const tenant = crypto.randomUUID(),
  actor = crypto.randomUUID();
const recorded = "2026-11-07T00:00:00.123456Z";
const device: Device = {
  id: crypto.randomUUID(),
  tenant_id: tenant,
  asset_tag: "FICTIONAL-01",
  name: "Fictional lab device",
  profile: "other",
  description: "",
  version: 1,
  created_at: recorded,
  updated_at: recorded,
  archived_at: null,
  archive_reason: null,
};
const segment: Segment = {
  id: crypto.randomUUID(),
  tenant_id: tenant,
  slug: "fictional-lab",
  name: "Fictional lab",
  capture_scope: "Synthetic lab metadata only",
  created_at: recorded,
  description: "",
  version: 1,
  updated_at: recorded,
  archived_at: null,
  archive_reason: null,
};
const mapping: Mapping = {
  id: crypto.randomUUID(),
  tenant_id: tenant,
  device_id: device.id,
  capture_segment_id: segment.id,
  version: 1,
  created_at: recorded,
};
function draft(): MappingDraft {
  return {
    ...mappingDraft(),
    address: "2001:db8::20",
    confidence: "medium",
    rationale: "Human review of fictional static identity.",
  };
}
function revision(version = 1): MappingRevision {
  return {
    id: crypto.randomUUID(),
    tenant_id: tenant,
    mapping_id: mapping.id,
    version,
    address: "2001:db8::20",
    identity_confidence: "medium",
    state: "active",
    effective_from: recorded,
    effective_until: null,
    rationale: draft().rationale,
    actor_user_id: actor,
    recorded_at: recorded,
  };
}
function harness(
  handler: (operation: string, args: unknown) => Promise<unknown>,
) {
  let state: SessionState = {
    status: "ready",
    epoch: 4,
    user: {
      id: actor,
      tenant_id: tenant,
      username: "fictional",
      display_name: "Fictional admin",
      role: "admin",
      active: true,
      version: 1,
    },
  };
  const calls: string[] = [];
  const session = {
    getSnapshot: () => state,
    async request(operation: string, args: unknown) {
      calls.push(operation);
      return handler(operation, args);
    },
  } as unknown as SessionController;
  return {
    session,
    calls,
    change: (next: SessionState) => {
      state = next;
    },
  };
}
const create = "create_mapping_api_v1_device_mappings_post";
const detail = "mapping_detail_api_v1_device_mappings__mapping_id__get";
const history =
  "mapping_history_api_v1_device_mappings__mapping_id__revisions_get";
const publish =
  "publish_mapping_api_v1_device_mappings__mapping_id__revisions_post";
function unknown(error: unknown) {
  return error instanceof ApiFailure && error.outcome === "unknown";
}

test("new mapping requires explicit confidence and uses server time without a client timestamp", () => {
  assert.equal(mappingDraft().confidence, "");
  assert.throws(
    () => buildMappingIntent(device, segment, { ...draft(), confidence: "" }),
    ConfigurationValidation,
  );
  const intent = buildMappingIntent(device, segment, draft());
  assert.equal(intent.args.body.effective_from, null);
  assert.equal(intent.operation, create);
  assert.equal(Object.hasOwn(intent.args.body, "tenant_id"), false);
  assert.ok(Object.isFrozen(intent.args.body));
  assert.ok(Object.isFrozen(intent.scope));
});
test("latest scheduled revision supplies fields without copying its start or rationale", () => {
  const source = revision(7);
  source.effective_from = "2030-01-01T00:00:00Z";
  source.effective_until = "2031-01-01T00:00:00Z";
  const copy = mappingDraft(source);
  assert.equal(copy.start, "");
  assert.equal(copy.end, source.effective_until);
  assert.equal(copy.rationale, "");
  copy.address = "192.0.2.30";
  assert.equal(source.address, "2001:db8::20");
  const intent = buildMappingIntent(device, segment, draft(), {
    ...mapping,
    version: 7,
  });
  assert.ok("version" in intent.args.body && intent.args.body.version === 7);
});
test("stable scope, archived inventory and exhausted versions fail before transport", () => {
  for (const [selected, scope, parent] of [
    [{ ...device, archived_at: recorded }, segment, undefined],
    [device, { ...segment, tenant_id: crypto.randomUUID() }, undefined],
    [device, segment, { ...mapping, device_id: crypto.randomUUID() }],
    [device, segment, { ...mapping, capture_segment_id: crypto.randomUUID() }],
    [device, segment, { ...mapping, version: 2 ** 31 - 1 }],
  ] as [Device, Segment, Mapping | undefined][])
    assert.throws(
      () => buildMappingIntent(selected, scope, draft(), parent),
      ConfigurationValidation,
    );
});
test("retirement retains an explicit address and requires an existing mapping", () => {
  const value = { ...draft(), state: "retired" as const };
  assert.throws(
    () => buildMappingIntent(device, segment, value),
    ConfigurationValidation,
  );
  const intent = buildMappingIntent(device, segment, value, mapping);
  assert.ok(
    "state" in intent.args.body && intent.args.body.state === "retired",
  );
  assert.equal(intent.args.body.address, value.address);
});
test("UTC scheduling preserves microseconds and rejects malformed identity or dates", () => {
  const source = {
    ...draft(),
    start: "2030-01-01T00:00:00.000001Z",
    end: "2030-01-01T00:00:00.000002Z",
  };
  assert.equal(
    buildMappingIntent(device, segment, source).args.body.effective_from,
    source.start,
  );
  for (const change of [
    { end: source.start },
    { start: "2030-02-30T00:00:00Z" },
    { address: "hostname.test" },
    { address: "192.0.2.20/24" },
    { address: "fe80::1%eth0" },
    { rationale: "short" },
    { rationale: "x".repeat(501) },
  ])
    assert.throws(
      () => buildMappingIntent(device, segment, { ...source, ...change }),
      ConfigurationValidation,
    );
});
test("creation acknowledgement is read through its owned parent and original revision", async () => {
  const row = revision();
  const h = harness(async (operation) =>
    operation === history ? { items: [row], next_version: null } : mapping,
  );
  assert.deepEqual(
    await sendMappingIntent(
      h.session,
      buildMappingIntent(device, segment, draft()),
    ),
    row,
  );
  assert.deepEqual(h.calls, [create, detail, history]);
});
test("publication acknowledgement is bound to version, scope and actor", async () => {
  const row = revision(2);
  const h = harness(async (operation) =>
    operation === publish ? row : { ...mapping, version: 2 },
  );
  assert.deepEqual(
    await sendMappingIntent(
      h.session,
      buildMappingIntent(device, segment, draft(), mapping),
    ),
    row,
  );
  assert.deepEqual(h.calls, [publish, detail]);
});
const mismatches: [string, (row: MappingRevision) => void][] = [
  [
    "tenant",
    (row) => {
      row.tenant_id = crypto.randomUUID();
    },
  ],
  [
    "actor",
    (row) => {
      row.actor_user_id = crypto.randomUUID();
    },
  ],
  [
    "mapping",
    (row) => {
      row.mapping_id = crypto.randomUUID();
    },
  ],
  [
    "version",
    (row) => {
      row.version++;
    },
  ],
  [
    "address",
    (row) => {
      row.address = "192.0.2.99";
    },
  ],
  [
    "confidence",
    (row) => {
      row.identity_confidence = "high";
    },
  ],
  [
    "state",
    (row) => {
      row.state = "retired";
    },
  ],
  [
    "start",
    (row) => {
      row.effective_from = "2030-01-01T00:00:00Z";
    },
  ],
  [
    "end",
    (row) => {
      row.effective_until = "2030-01-01T00:00:00Z";
    },
  ],
];
for (const [name, change] of mismatches)
  test(`mismatched ${name} stays uncertain without retry`, async () => {
    const row = revision(2);
    change(row);
    const h = harness(async () => row);
    await assert.rejects(
      sendMappingIntent(
        h.session,
        buildMappingIntent(device, segment, draft(), mapping),
      ),
      unknown,
    );
    assert.deepEqual(h.calls, [publish]);
  });
test("a failed or mismatched read after POST cannot falsely report rejection", async () => {
  for (const problem of [
    new ApiFailure("unavailable", "rejected", 503),
    { ...mapping, device_id: crypto.randomUUID() },
  ]) {
    const h = harness(async (operation) => {
      if (operation === publish) return revision(2);
      if (problem instanceof Error) throw problem;
      return problem;
    });
    await assert.rejects(
      sendMappingIntent(
        h.session,
        buildMappingIntent(device, segment, draft(), mapping),
      ),
      unknown,
    );
    assert.deepEqual(h.calls, [publish, detail]);
  }
});
test("authority change after POST prevents reads under another session", async () => {
  const h = harness(async () => {
    h.change({ status: "anonymous", epoch: 5 });
    return mapping;
  });
  await assert.rejects(
    sendMappingIntent(h.session, buildMappingIntent(device, segment, draft())),
    unknown,
  );
  assert.deepEqual(h.calls, [create]);
});
test("transport failure never triggers another publication", async () => {
  const h = harness(async () => {
    throw new ApiFailure("network", "unknown");
  });
  await assert.rejects(
    sendMappingIntent(
      h.session,
      buildMappingIntent(device, segment, draft(), mapping),
    ),
    unknown,
  );
  assert.deepEqual(h.calls, [publish]);
});
test("segment drafts preserve safe text and reject invalid immutable metadata", () => {
  const intent = buildSegmentIntent(
    "fictional-lab",
    "Fictional <img src=x>",
    "Synthetic metadata boundary only.",
  );
  assert.equal(intent.body.name, "Fictional <img src=x>");
  assert.ok(Object.isFrozen(intent.body));
  for (const slug of ["X", "bad space", "1-lab", "lab_underscore"])
    assert.throws(
      () => buildSegmentIntent(slug, "Fictional", "Synthetic scope only"),
      ConfigurationValidation,
    );
  assert.throws(
    () => buildSegmentIntent("lab-a", "invalid\nname", "Synthetic scope only"),
    ConfigurationValidation,
  );
});
test("segment acknowledgement matches its exact owned immutable record", async () => {
  const h = harness(async () => segment);
  assert.deepEqual(
    await sendSegmentIntent(
      h.session,
      buildSegmentIntent(segment.slug, segment.name, segment.capture_scope),
    ),
    segment,
  );
  assert.deepEqual(h.calls, [
    "create_segment_api_v1_capture_segments_post",
    "segment_detail_api_v1_capture_segments__segment_id__get",
  ]);
});
test("a wrong segment acknowledgement cannot initiate an unrelated lookup", async () => {
  const h = harness(async () => ({
    ...segment,
    capture_scope: "Different synthetic scope",
  }));
  await assert.rejects(
    sendSegmentIntent(
      h.session,
      buildSegmentIntent(segment.slug, segment.name, segment.capture_scope),
    ),
    unknown,
  );
  assert.equal(h.calls.length, 1);
});

test("retained device reads enforce scope and role-specific receipt disclosure", () => {
  const admin = harness(async () => device).session.getSnapshot().user!;
  const viewer = { ...admin, role: "viewer" } as const;
  const erased: DeviceRead = {
    id: device.id,
    tenant_id: device.tenant_id,
    version: 2,
    created_at: recorded,
    updated_at: recorded,
    archived_at: recorded,
    state: "erased",
    erasure_id: crypto.randomUUID(),
  };
  const redacted = { ...erased, erasure_id: null };
  assert.equal(checkedDeviceDetail(erased, admin, device.id), erased);
  assert.equal(checkedDeviceDetail(redacted, viewer, device.id), redacted);
  assert.match(deviceOptionLabel(erased), new RegExp(device.id));
  assert.doesNotMatch(
    deviceOptionLabel(erased),
    /FICTIONAL-01|Fictional lab device/,
  );
  assert.throws(
    () => checkedDeviceDetail(erased, viewer, device.id),
    ApiFailure,
  );
  assert.throws(
    () => checkedDeviceDetail(redacted, admin, device.id),
    ApiFailure,
  );
  assert.throws(() => checkedDeviceDetail(erased, admin, actor), ApiFailure);
  assert.throws(
    () =>
      checkedDeviceDetail({ ...redacted, tenant_id: actor }, viewer, device.id),
    ApiFailure,
  );
  const page = { items: [erased], next_cursor: erased.id };
  assert.equal(
    checkedDevicePage(page, admin, { include_archived: true }),
    page,
  );
  assert.throws(
    () => checkedDevicePage(page, admin, { include_archived: false }),
    ApiFailure,
  );
  assert.throws(
    () =>
      checkedDevicePage({ ...page, next_cursor: actor }, admin, {
        include_archived: true,
      }),
    ApiFailure,
  );
  assert.throws(
    () =>
      checkedDevicePage({ ...page, items: [erased, erased] }, admin, {
        include_archived: true,
      }),
    ApiFailure,
  );
  assert.throws(
    () => buildMappingIntent(erased, segment, draft()),
    ConfigurationValidation,
  );
});
