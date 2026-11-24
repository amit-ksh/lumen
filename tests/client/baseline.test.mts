import assert from "node:assert/strict";
import { test } from "node:test";
import {
  buildPublication,
  checkPublicationReceipt,
  initialDraft,
  PolicyValidation,
  type BaselineDraft,
  type BaselineSnapshot,
} from "../../apps/web/src/components/baseline-draft.ts";

const device = crypto.randomUUID(),
  segment = crypto.randomUUID(),
  tenant = crypto.randomUUID(),
  owner = crypto.randomUUID(),
  baseline = crypto.randomUUID();
function draft(): BaselineDraft {
  return {
    ...initialDraft(owner),
    rationale: "Human approval of fictional lab configuration.",
    peers: [
      {
        key: "p",
        address: "2001:db8::20",
        label: "Fictional peer",
        deviceId: device,
      },
    ],
    services: [
      {
        key: "s",
        peerAddress: "2001:db8::20",
        transport: "tcp",
        port: "0",
        service: "",
      },
    ],
  };
}
function receipt(): BaselineSnapshot {
  return {
    id: crypto.randomUUID(),
    tenant_id: tenant,
    baseline_id: baseline,
    version: 8,
    state: "active",
    owner_user_id: owner,
    approved_by_user_id: owner,
    rationale: draft().rationale,
    recorded_at: "2026-11-06T00:00:00Z",
    effective_from: "2026-11-06T00:00:00Z",
    effective_until: null,
    peer_count: 1,
    service_count: 1,
    connection_byte_limit: null,
    peers: [
      {
        id: crypto.randomUUID(),
        address: "2001:db8::20",
        label: "Fictional peer",
        peer_device_id: device,
      },
    ],
    services: [
      {
        id: crypto.randomUUID(),
        peer_address: "2001:db8::20",
        transport: "tcp",
        port: 0,
        service: null,
      },
    ],
  };
}
test("reviewed full snapshot retains peer annotation, explicit zero port and nullable label", () => {
  const result = buildPublication(device, segment, 7, draft());
  assert.equal(result.body.services[0].port, 0);
  assert.equal(result.body.services[0].service, null);
  assert.equal(result.body.peers[0].peer_device_id, device);
  assert.equal(result.body.expected_version, 7);
  assert.equal(result.body.effective_from, null);
  assert.equal(
    checkPublicationReceipt(receipt(), result, tenant, baseline, owner),
    true,
  );
});
test("review payload does not retain mutable draft aliases", () => {
  const source = draft(),
    result = buildPublication(device, segment, 7, source);
  source.peers[0].address = "198.51.100.50";
  source.services[0].port = "65535";
  assert.equal(result.body.peers[0].address, "2001:db8::20");
  assert.equal(result.body.services[0].port, 0);
  assert.ok(Object.isFrozen(result.body.peers[0]));
  assert.ok(Object.isFrozen(result.body.services));
  assert.ok(Object.isFrozen(result));
});
test("new draft copies full published content without copying a historical start or rationale", () => {
  const latest = receipt();
  latest.effective_from = "2027-01-01T00:00:00Z";
  latest.effective_until = "2027-02-01T00:00:00Z";
  const result = initialDraft(crypto.randomUUID(), latest);
  assert.equal(result.owner, owner);
  assert.equal(result.start, "");
  assert.equal(result.end, latest.effective_until);
  assert.equal(result.rationale, "");
  assert.equal(result.services[0].port, "0");
  result.peers[0].label = "Changed draft";
  assert.equal(latest.peers[0].label, "Fictional peer");
});
test("removed or changed peer never silently widens a scoped service", () => {
  const source = draft();
  source.peers = [];
  assert.throws(
    () => buildPublication(device, segment, 7, source),
    /peer still present/,
  );
  source.peers = draft().peers;
  source.peers[0].address = "2001:db8::30";
  assert.throws(
    () => buildPublication(device, segment, 7, source),
    /peer still present/,
  );
});
test("empty active policy and explicit retirement remain distinct", () => {
  const source = draft();
  source.peers = [];
  source.services = [];
  assert.equal(
    buildPublication(device, segment, 0, source).body.state,
    "active",
  );
  source.state = "retired";
  assert.throws(
    () => buildPublication(device, segment, 0, source),
    /no published baseline/,
  );
  source.peers = draft().peers;
  source.services = draft().services;
  const result = buildPublication(device, segment, 7, source);
  assert.deepEqual(
    [result.body.state, result.body.peers, result.body.services],
    ["retired", [], []],
  );
});
for (const port of ["", "-1", "65536", "1.5", "1e3", "NaN", " 0"])
  test(`port ${JSON.stringify(port)} cannot become an implicit approval`, () => {
    const source = draft();
    source.services[0].port = port;
    assert.throws(
      () => buildPublication(device, segment, 7, source),
      PolicyValidation,
    );
  });
test("upper port, explicit device-wide scope and protocol-only policy are preserved", () => {
  const source = draft();
  source.services[0].port = "65535";
  source.services[0].peerAddress = "";
  assert.equal(
    buildPublication(device, segment, 7, source).body.services[0].port,
    65535,
  );
  source.services[0].transport = "icmp";
  assert.throws(
    () => buildPublication(device, segment, 7, source),
    /cannot include a port/,
  );
  source.services[0].port = "";
  assert.equal(
    buildPublication(device, segment, 7, source).body.services[0].port,
    null,
  );
});
test("microsecond scheduling remains exact and equal/reversed intervals are rejected", () => {
  const source = draft();
  source.start = "2027-01-01T00:00:00.000001Z";
  source.end = "2027-01-01T00:00:00.000002Z";
  assert.equal(
    buildPublication(device, segment, 7, source).body.effective_from,
    source.start,
  );
  source.end = source.start;
  assert.throws(
    () => buildPublication(device, segment, 7, source),
    /later than/,
  );
  source.end = "2027-01-01T00:00:00Z";
  assert.throws(
    () => buildPublication(device, segment, 7, source),
    /later than/,
  );
});
test("generated contract rejects malformed IPs, calendar dates, labels and reference identifiers before review", () => {
  for (const change of [
    (d: BaselineDraft) => {
      d.peers[0].address = "not-an-ip";
      d.services = [];
    },
    (d: BaselineDraft) => {
      d.start = "2027-02-30T00:00:00Z";
    },
    (d: BaselineDraft) => {
      d.owner = "not-an-owner";
    },
    (d: BaselineDraft) => {
      d.services[0].service = "TLS payload";
    },
    (d: BaselineDraft) => {
      d.peers[0].deviceId = "not-an-inventory-id";
    },
  ]) {
    const source = draft();
    change(source);
    assert.throws(
      () => buildPublication(device, segment, 7, source),
      PolicyValidation,
    );
  }
});
test("duplicate peers/service tuples and over-bound snapshots cannot be approved", () => {
  const source = draft();
  source.peers.push({ ...source.peers[0], key: "other" });
  assert.throws(() => buildPublication(device, segment, 7, source), /unique/);
  source.peers = draft().peers;
  source.services.push({ ...source.services[0], key: "other" });
  assert.throws(() => buildPublication(device, segment, 7, source), /unique/);
  source.peers = Array.from({ length: 101 }, (_, i) => ({
    key: String(i),
    address: "198.51.100.20",
    label: "",
    deviceId: "",
  }));
  assert.throws(
    () => buildPublication(device, segment, 7, source),
    /at most 100/,
  );
});
test("receipt comparison accepts canonical IP spelling and server order", () => {
  const source = draft();
  source.peers[0].address = "2001:0db8:0000:0000:0000:0000:0000:0020";
  source.services[0].peerAddress = source.peers[0].address;
  assert.ok(
    checkPublicationReceipt(
      receipt(),
      buildPublication(device, segment, 7, source),
      tenant,
      baseline,
      owner,
    ),
  );
});
test("schema-valid mismatched scope, actor, version, ownership or snapshot is not acknowledged", () => {
  const intent = buildPublication(device, segment, 7, draft());
  for (const change of [
    (r: BaselineSnapshot) => {
      r.baseline_id = crypto.randomUUID();
    },
    (r: BaselineSnapshot) => {
      r.tenant_id = crypto.randomUUID();
    },
    (r: BaselineSnapshot) => {
      r.approved_by_user_id = crypto.randomUUID();
    },
    (r: BaselineSnapshot) => {
      r.owner_user_id = crypto.randomUUID();
    },
    (r: BaselineSnapshot) => {
      r.version++;
    },
    (r: BaselineSnapshot) => {
      r.peers[0].label = "Different approval";
    },
    (r: BaselineSnapshot) => {
      r.services[0].port = 65535;
    },
    (r: BaselineSnapshot) => {
      r.peers = [];
    },
    (r: BaselineSnapshot) => {
      r.effective_until = "2027-01-01T00:00:00Z";
    },
  ]) {
    const result = receipt();
    change(result);
    assert.equal(
      checkPublicationReceipt(result, intent, tenant, baseline, owner),
      false,
    );
  }
});

test("connection limit stays exact across reviewed publication, receipt and copied draft", () => {
  for (const value of ["1", "9007199254740993", "9223372036854775807"]) {
    const source = draft();
    source.connectionByteLimit = value;
    const intent = buildPublication(device, segment, 7, source);
    assert.equal(intent.body.connection_byte_limit, value);
    const result = { ...receipt(), connection_byte_limit: value };
    assert.equal(
      checkPublicationReceipt(result, intent, tenant, baseline, owner),
      true,
    );
    assert.equal(initialDraft(owner, result).connectionByteLimit, value);
    assert.equal(
      checkPublicationReceipt(
        { ...result, connection_byte_limit: "2" },
        intent,
        tenant,
        baseline,
        owner,
      ),
      false,
    );
    assert.equal(
      checkPublicationReceipt(
        { ...result, connection_byte_limit: undefined },
        intent,
        tenant,
        baseline,
        owner,
      ),
      false,
    );
    source.connectionByteLimit = "3";
    assert.equal(intent.body.connection_byte_limit, value);
  }
});

test("volume disabling and baseline retirement explicitly review null", () => {
  const source = draft();
  source.connectionByteLimit = "";
  const disabled = buildPublication(device, segment, 7, source);
  assert.equal(disabled.body.connection_byte_limit, null);
  assert.equal(
    checkPublicationReceipt(
      { ...receipt(), connection_byte_limit: "500" },
      disabled,
      tenant,
      baseline,
      owner,
    ),
    false,
  );
  source.connectionByteLimit = "9223372036854775807";
  source.state = "retired";
  assert.equal(
    buildPublication(device, segment, 7, source).body.connection_byte_limit,
    null,
  );
  assert.equal(
    initialDraft(owner, { ...receipt(), connection_byte_limit: null })
      .connectionByteLimit,
    "",
  );
});

test("connection limits reject noncanonical or out-of-range text before dispatch", () => {
  for (const value of [
    "0",
    "-1",
    "+1",
    "01",
    "1.0",
    "1e3",
    " 1",
    "1 ",
    "1\n",
    "1\r",
    "1\r\n",
    "1\u2028",
    "1\u2029",
    "１２",
    "١",
    "9223372036854775808",
    "10000000000000000000",
  ]) {
    const source = draft();
    source.connectionByteLimit = value;
    assert.throws(
      () => buildPublication(device, segment, 7, source),
      /1 through 9223372036854775807/,
    );
  }
});
test("approved DNS domains are normalized, reviewed and checked in the receipt", () => {
  const source = draft();
  source.domains = " Corp.Example.TEST.\n\nvendor-lab.test\r\n";
  const result = buildPublication(device, segment, 7, source);
  assert.deepEqual(result.body.approved_domains, [
    "corp.example.test",
    "vendor-lab.test",
  ]);
  assert.throws(() =>
    (result.body.approved_domains as string[]).push("x.test"),
  );
  const stored = {
    ...receipt(),
    approved_domains: [
      { id: crypto.randomUUID(), suffix: "vendor-lab.test" },
      { id: crypto.randomUUID(), suffix: "corp.example.test" },
    ],
  };
  assert.equal(
    checkPublicationReceipt(stored, result, tenant, baseline, owner),
    true,
  );
  assert.equal(
    checkPublicationReceipt(receipt(), result, tenant, baseline, owner),
    false,
    "a receipt that dropped the approved domains is not acknowledged",
  );
  assert.deepEqual(initialDraft(owner, stored).domains.split("\n").sort(), [
    "corp.example.test",
    "vendor-lab.test",
  ]);
});

test("approved DNS domains reject real, wildcard, markup, duplicate and over-bound entries", () => {
  for (const value of [
    "example.com",
    "*.corp.test",
    "<script>.test",
    "bad name.test",
    "a..test",
    "corp.test\ncorp.test",
    "x",
    Array.from({ length: 101 }, (_, index) => `d${index}.test`).join("\n"),
  ]) {
    const source = draft();
    source.domains = value;
    assert.throws(
      () => buildPublication(device, segment, 7, source),
      PolicyValidation,
      value,
    );
  }
});

test("retirement publishes no approved domains even when the draft has some", () => {
  const source = draft();
  source.domains = "corp.example.test";
  source.state = "retired";
  assert.deepEqual(
    buildPublication(device, segment, 7, source).body.approved_domains,
    [],
  );
});
