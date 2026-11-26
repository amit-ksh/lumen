import assert from "node:assert/strict";
import test, { afterEach } from "node:test";
import { BrowserApi, ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import { SessionController } from "../../apps/web/src/lib/session.ts";
import {
  assistanceDraft,
  assistanceWithAiSummary,
  deferred,
  fakeFetch,
  id,
  json,
  session,
} from "./fixtures.mts";

const controllers = new Set<SessionController>();
afterEach(() => {
  for (const controller of controllers) controller.destroy();
  controllers.clear();
});
const target = { id, kind: "manual" as const, version: 1 };
function ready() {
  return {
    ...session(),
    expires_at: new Date(Date.now() + 60_000).toISOString(),
  };
}
function create(response: ReturnType<typeof assistanceDraft>) {
  const fake = fakeFetch((_, __, index) =>
    json(index === 0 ? ready() : response),
  );
  const controller = new SessionController(
    new BrowserApi({ fetch: fake.fetcher }),
  );
  controllers.add(controller);
  return { controller, fake };
}

test("prepare a bound local draft without submitting a note or changing an investigation", async () => {
  const { prepareAssistance } =
    await import("../../apps/web/src/components/assistance-draft.ts");
  const response = assistanceDraft();
  const { controller, fake } = create(response);
  await controller.refresh();
  const result = await prepareAssistance(controller, target);
  assert.equal(result.analysis.draft, response.analysis.draft);
  assert.equal(fake.calls.length, 2);
  assert.ok(
    fake.calls[1].url.endsWith(`/incidents/${id}/assistance?kind=manual`),
  );
  assert.equal(fake.calls[1].init.body, undefined);
  assert.ok(!fake.calls.some((call) => call.url.includes("/notes")));
});

test("reject a well-shaped draft whose local case identity belongs to another investigation", async () => {
  const { prepareAssistance } =
    await import("../../apps/web/src/components/assistance-draft.ts");
  const response = assistanceDraft();
  response.bundle.local_references[0].record_id =
    "00000000-0000-0000-0000-000000000001";
  const { controller } = create(response);
  await controller.refresh();
  await assert.rejects(
    prepareAssistance(controller, target),
    (error: unknown) =>
      error instanceof ApiFailure && error.code === "invalid_response",
  );
});

const invalidReplies: {
  name: string;
  change: (value: ReturnType<typeof assistanceDraft>) => void;
  code?: "conflict";
}[] = [
  {
    name: "case version",
    change: (value) => {
      value.bundle.minimized_evidence.case.version = 2;
    },
    code: "conflict",
  },
  {
    name: "case kind",
    change: (value) => {
      value.bundle.minimized_evidence.case.kind = "network";
    },
  },
  {
    name: "digest",
    change: (value) => {
      value.analysis.facts_sha256 = "f".repeat(64);
    },
  },
  {
    name: "missing local map",
    change: (value) => {
      value.bundle.local_references = [];
    },
  },
  {
    name: "duplicate local ref",
    change: (value) => {
      value.bundle.local_references.push(value.bundle.local_references[0]);
    },
  },
  {
    name: "wrong local resource",
    change: (value) => {
      value.bundle.local_references[0].resource = "alert";
    },
  },
  {
    name: "dangling citation",
    change: (value) => {
      value.analysis.missing_evidence[0].references = [
        "case:" + "b".repeat(64),
      ];
    },
  },
  {
    name: "foreign parent alert",
    change: (value) => {
      value.bundle.local_references[0].parent_alert_id = id;
    },
  },
  {
    name: "missing disabled reason",
    change: (value) => {
      value.analysis.reason = null;
    },
  },
  {
    name: "provider on deterministic result",
    change: (value) => {
      value.analysis.model_version = "unreviewed-model";
    },
  },
  {
    name: "empty summary",
    change: (value) => {
      value.analysis.summary = "";
    },
  },
  {
    name: "blank draft",
    change: (value) => {
      value.analysis.draft = "   ";
    },
  },
  {
    name: "blank assisted identity",
    change: (value) => {
      value.analysis.mode = "ai_assisted";
      value.analysis.reason = null;
      value.analysis.model_version = " ";
    },
  },
];

for (const sample of invalidReplies) {
  test(`reject unusable assistance: ${sample.name}`, async () => {
    const { prepareAssistance } =
      await import("../../apps/web/src/components/assistance-draft.ts");
    const response = assistanceDraft();
    sample.change(response);
    const { controller } = create(response);
    await controller.refresh();
    await assert.rejects(
      prepareAssistance(controller, target),
      (error: unknown) =>
        error instanceof ApiFailure &&
        error.code === (sample.code ?? "invalid_response"),
    );
  });
}

test("viewer capability rejects preparation before dispatch", async () => {
  const { prepareAssistance } =
    await import("../../apps/web/src/components/assistance-draft.ts");
  const value = ready();
  value.user.role = "viewer";
  const fake = fakeFetch(() => json(value));
  const controller = new SessionController(
    new BrowserApi({ fetch: fake.fetcher }),
  );
  controllers.add(controller);
  await controller.refresh();
  await assert.rejects(
    prepareAssistance(controller, target),
    (error: unknown) =>
      error instanceof ApiFailure &&
      error.code === "forbidden" &&
      error.outcome === "not_sent",
  );
  assert.equal(fake.calls.length, 1);
});

for (const change of [
  "session",
  "actor",
  "tenant",
  "role",
  "selection",
  "cancel",
] as const) {
  test(`an in-flight draft is discarded after ${change} changes`, async () => {
    const { prepareAssistance } =
      await import("../../apps/web/src/components/assistance-draft.ts");
    const pending = deferred<Response>();
    const fake = fakeFetch((_, __, index) =>
      index === 0 ? json(ready()) : pending.promise,
    );
    const controller = new SessionController(
      new BrowserApi({ fetch: fake.fetcher }),
    );
    controllers.add(controller);
    await controller.refresh();
    const selected = { ...target };
    const abort = new AbortController();
    const work = prepareAssistance(controller, selected, abort.signal);
    const expected =
      change === "cancel"
        ? "aborted"
        : change === "selection"
          ? "conflict"
          : "session_changed";
    const rejected = assert.rejects(
      work,
      (error: unknown) =>
        error instanceof ApiFailure && error.code === expected,
    );
    if (change === "session") controller.suspend();
    else if (change === "actor")
      controller.getSnapshot().user!.id =
        "00000000-0000-0000-0000-000000000001";
    else if (change === "tenant")
      controller.getSnapshot().user!.tenant_id =
        "00000000-0000-0000-0000-000000000001";
    else if (change === "role") controller.getSnapshot().user!.role = "analyst";
    else if (change === "selection") selected.version = 2;
    else abort.abort();
    pending.resolve(json(assistanceDraft()));
    await rejected;
    assert.equal(fake.calls.length, 2);
  });
}

test("an already cancelled preparation never dispatches", async () => {
  const { prepareAssistance } =
    await import("../../apps/web/src/components/assistance-draft.ts");
  const { controller, fake } = create(assistanceDraft());
  await controller.refresh();
  const abort = new AbortController();
  abort.abort();
  await assert.rejects(
    prepareAssistance(controller, target, abort.signal),
    (error: unknown) =>
      error instanceof ApiFailure &&
      error.code === "aborted" &&
      error.outcome === "not_sent",
  );
  assert.equal(fake.calls.length, 1);
});

test("poll the AI summary state with a read-only request that carries no body", async () => {
  const { pollAssistance } =
    await import("../../apps/web/src/components/assistance-draft.ts");
  const response = assistanceDraft();
  response.generation = { state: "pending", reason: null, ai_analysis: null };
  const { controller, fake } = create(response);
  await controller.refresh();
  const result = await pollAssistance(controller, target);
  assert.equal(result.generation.state, "pending");
  assert.equal(fake.calls[1].init.method ?? "GET", "GET");
  assert.equal(fake.calls[1].init.body, undefined);
  assert.ok(
    fake.calls[1].url.endsWith(`/incidents/${id}/assistance?kind=manual`),
  );
});

test("an offered AI summary is validated and never replaces the deterministic text", async () => {
  const { prepareAssistance } =
    await import("../../apps/web/src/components/assistance-draft.ts");
  const response = assistanceWithAiSummary();
  const { controller } = create(response);
  await controller.refresh();
  const result = await prepareAssistance(controller, target);
  assert.equal(result.analysis.mode, "deterministic");
  assert.equal(result.generation.ai_analysis?.mode, "ai_assisted");
  assert.equal(result.analysis.draft, response.analysis.draft);
});

const invalidGenerations: {
  name: string;
  change: (value: ReturnType<typeof assistanceDraft>) => void;
}[] = [
  {
    name: "succeeded without a summary",
    change: (value) => {
      value.generation = {
        state: "succeeded",
        reason: null,
        ai_analysis: null,
      };
    },
  },
  {
    name: "summary for other facts",
    change: (value) => {
      Object.assign(value, assistanceWithAiSummary());
      value.generation.ai_analysis!.facts_sha256 = "1".repeat(64);
    },
  },
  {
    name: "summary with a dangling citation",
    change: (value) => {
      Object.assign(value, assistanceWithAiSummary());
      value.generation.ai_analysis!.missing_evidence = [
        { text: "Unsupported", references: ["case:" + "b".repeat(64)] },
      ];
    },
  },
  {
    name: "summary labelled deterministic",
    change: (value) => {
      Object.assign(value, assistanceWithAiSummary());
      value.generation.ai_analysis!.mode = "deterministic";
    },
  },
];
for (const sample of invalidGenerations) {
  test(`reject unusable AI summary: ${sample.name}`, async () => {
    const { prepareAssistance } =
      await import("../../apps/web/src/components/assistance-draft.ts");
    const response = assistanceDraft();
    sample.change(response);
    const { controller } = create(response);
    await controller.refresh();
    await assert.rejects(
      prepareAssistance(controller, target),
      (error: unknown) =>
        error instanceof ApiFailure && error.code === "invalid_response",
    );
  });
}

test("polling backs off 2/3/5/8/10 seconds and stops after sixty seconds of waiting", async () => {
  const { pollDelay, POLL_LIMIT_MS, isWorking, failureText } =
    await import("../../apps/web/src/components/assistance-poll.ts");
  const delays: number[] = [];
  for (let attempt = 0; ; attempt++) {
    const delay = pollDelay(attempt);
    if (delay === null) break;
    delays.push(delay);
    assert.ok(attempt < 100);
  }
  assert.deepEqual(delays.slice(0, 6), [2000, 3000, 5000, 8000, 10000, 10000]);
  assert.ok(delays.reduce((a, b) => a + b, 0) < POLL_LIMIT_MS + 10_000);
  assert.ok(isWorking("pending") && isWorking("running"));
  for (const state of [
    "disabled",
    "not_requested",
    "succeeded",
    "rejected",
    "failed",
  ] as const)
    assert.equal(isWorking(state), false);
  // Closed text only: an unknown reason never leaks provider detail.
  assert.match(failureText("timeout"), /took too long/);
  assert.match(failureText("lease_lost"), /could not be prepared/);
  assert.match(failureText(null), /could not be prepared/);
});
