import assert from "node:assert/strict";
import test, { afterEach } from "node:test";
import { BrowserApi, ApiFailure } from "../../apps/web/src/lib/api/client.ts";
import { SessionController } from "../../apps/web/src/lib/session.ts";
import {
  assistanceDraft,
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
