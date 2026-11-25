import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import type { components } from "../lib/api/generated/schema.d.ts";
import type { DeviceRead } from "./device-read.ts";
import type { SessionController } from "../lib/session.ts";
import * as validators from "../lib/api/generated/validators.cjs";
import {
  ConfigurationValidation,
  canonicalAddress,
  readable,
  timeKey,
  utc,
} from "./configuration-values.ts";

export type Mapping =
  Outputs["mapping_detail_api_v1_device_mappings__mapping_id__get"];
export type MappingRevision =
  Outputs["publish_mapping_api_v1_device_mappings__mapping_id__revisions_post"];
export type Device = components["schemas"]["DeviceView"];
export type Segment =
  Outputs["segment_detail_api_v1_capture_segments__segment_id__get"];
export type MappingDraft = {
  address: string;
  confidence: "" | "low" | "medium" | "high";
  state: "active" | "retired";
  start: string;
  end: string;
  rationale: string;
};
type Scope = { tenant: string; device: string; segment: string };
export type MappingIntent = (
  | {
      operation: "create_mapping_api_v1_device_mappings_post";
      args: Inputs["create_mapping_api_v1_device_mappings_post"];
    }
  | {
      operation: "publish_mapping_api_v1_device_mappings__mapping_id__revisions_post";
      args: Inputs["publish_mapping_api_v1_device_mappings__mapping_id__revisions_post"];
    }
) & { scope: Scope };
export type SegmentIntent =
  Inputs["create_segment_api_v1_capture_segments_post"];

export function mappingDraft(source?: MappingRevision): MappingDraft {
  return {
    address: source?.address ?? "",
    confidence: source?.identity_confidence ?? "",
    state: source?.state ?? "active",
    start: "",
    end: source?.effective_until ?? "",
    rationale: "",
  };
}

export function buildMappingIntent(
  device: DeviceRead,
  segment: Segment,
  draft: MappingDraft,
  parent?: Mapping,
): MappingIntent {
  if (
    "state" in device ||
    device.archived_at !== null ||
    device.tenant_id !== segment.tenant_id ||
    (parent &&
      (parent.device_id !== device.id ||
        parent.capture_segment_id !== segment.id ||
        parent.tenant_id !== device.tenant_id))
  )
    throw new ConfigurationValidation(
      "The current device and capture scope must be confirmed before drafting.",
    );
  const start = utc(draft.start, "Effective start"),
    end = utc(draft.end, "Effective end");
  if (start && end && timeKey(end) <= timeKey(start))
    throw new ConfigurationValidation("Effective end must follow the start.");
  if (!draft.confidence)
    throw new ConfigurationValidation(
      "Choose an explicit configured identity confidence.",
    );
  const fields = {
    address: draft.address.trim(),
    identity_confidence: draft.confidence,
    effective_from: start,
    effective_until: end,
    rationale: readable(draft.rationale, 10, 500, "Mapping rationale"),
  };
  const scope = Object.freeze({
    tenant: device.tenant_id,
    device: device.id,
    segment: segment.id,
  });
  let result: MappingIntent;
  if (parent) {
    const args: Inputs["publish_mapping_api_v1_device_mappings__mapping_id__revisions_post"] =
      {
        path: { mapping_id: parent.id },
        body: { ...fields, version: parent.version, state: draft.state },
      };
    if (
      !validators.request_publish_mapping_api_v1_device_mappings__mapping_id__revisions_post(
        args,
      )
    )
      throw new ConfigurationValidation(
        "Check the host IP, confidence, version and UTC dates.",
      );
    Object.freeze(args.path);
    Object.freeze(args.body);
    Object.freeze(args);
    result = {
      operation:
        "publish_mapping_api_v1_device_mappings__mapping_id__revisions_post",
      args,
      scope,
    };
  } else {
    if (draft.state !== "active")
      throw new ConfigurationValidation(
        "A new mapping must start with an active revision.",
      );
    const args: Inputs["create_mapping_api_v1_device_mappings_post"] = {
      body: { ...fields, device_id: device.id, capture_segment_id: segment.id },
    };
    if (!validators.request_create_mapping_api_v1_device_mappings_post(args))
      throw new ConfigurationValidation(
        "Check the host IP, confidence, device, scope and UTC dates.",
      );
    Object.freeze(args.body);
    Object.freeze(args);
    result = {
      operation: "create_mapping_api_v1_device_mappings_post",
      args,
      scope,
    };
  }
  return Object.freeze(result);
}

export function buildSegmentIntent(
  slug: string,
  name: string,
  scope: string,
): SegmentIntent {
  const result: SegmentIntent = {
    body: {
      slug: slug.trim(),
      name: readable(name, 1, 100, "Segment name"),
      capture_scope: readable(scope, 10, 500, "Declared capture scope"),
    },
  };
  if (!validators.request_create_segment_api_v1_capture_segments_post(result))
    throw new ConfigurationValidation(
      "Use a 2–63 character lowercase slug with letters, digits and hyphens.",
    );
  Object.freeze(result.body);
  return Object.freeze(result);
}

function authority(session: SessionController) {
  const snapshot = session.getSnapshot();
  if (snapshot.status !== "ready" || !snapshot.user)
    throw new ApiFailure("session_required", "not_sent");
  if (snapshot.user.role !== "admin")
    throw new ApiFailure("forbidden", "not_sent");
  const user = snapshot.user;
  return {
    user,
    check() {
      const current = session.getSnapshot();
      if (
        current.status !== "ready" ||
        current.epoch !== snapshot.epoch ||
        current.user?.id !== user.id ||
        current.user.tenant_id !== user.tenant_id
      )
        throw new ApiFailure("session_changed", "unknown");
    },
  };
}
function unknown(problem: unknown): never {
  throw new ApiFailure(
    problem instanceof ApiFailure ? problem.code : "invalid_response",
    "unknown",
  );
}
function parentMatches(row: Mapping, intent: MappingIntent) {
  return (
    row.tenant_id === intent.scope.tenant &&
    row.device_id === intent.scope.device &&
    row.capture_segment_id === intent.scope.segment
  );
}
function revisionMatches(
  row: MappingRevision,
  intent: MappingIntent,
  mapping: string,
  actor: string,
) {
  const body = intent.args.body;
  try {
    return (
      row.mapping_id === mapping &&
      row.tenant_id === intent.scope.tenant &&
      row.actor_user_id === actor &&
      row.version === ("version" in body ? body.version + 1 : 1) &&
      row.state === ("state" in body ? body.state : "active") &&
      canonicalAddress(row.address) === canonicalAddress(body.address) &&
      row.identity_confidence === body.identity_confidence &&
      row.rationale === body.rationale &&
      timeKey(row.effective_from) ===
        timeKey(body.effective_from ?? row.recorded_at) &&
      (body.effective_until == null
        ? row.effective_until === null
        : row.effective_until !== null &&
          timeKey(row.effective_until) === timeKey(body.effective_until))
    );
  } catch {
    return false;
  }
}

export async function sendMappingIntent(
  session: SessionController,
  intent: MappingIntent,
): Promise<MappingRevision> {
  const access = authority(session);
  if (access.user.tenant_id !== intent.scope.tenant)
    throw new ApiFailure("session_changed", "not_sent");
  if (intent.operation === "create_mapping_api_v1_device_mappings_post") {
    const created = await session.request(intent.operation, intent.args);
    try {
      access.check();
      if (!parentMatches(created, intent) || created.version !== 1)
        throw new Error("scope_mismatch");
      const parent = await session.request(
        "mapping_detail_api_v1_device_mappings__mapping_id__get",
        { path: { mapping_id: created.id } },
      );
      access.check();
      if (
        !parentMatches(parent, intent) ||
        parent.id !== created.id ||
        parent.version < 1 ||
        parent.created_at !== created.created_at
      )
        throw new Error("scope_mismatch");
      const history = await session.request(
        "mapping_history_api_v1_device_mappings__mapping_id__revisions_get",
        {
          path: { mapping_id: created.id },
          query: { limit: 1, after_version: 0 },
        },
      );
      access.check();
      const revision = history.items[0];
      if (
        !revision ||
        "erasure_id" in revision ||
        !revisionMatches(revision, intent, parent.id, access.user.id) ||
        revision.recorded_at !== created.created_at
      )
        throw new Error("revision_mismatch");
      return revision;
    } catch (problem) {
      return unknown(problem);
    }
  }
  const revision = await session.request(intent.operation, intent.args);
  try {
    access.check();
    if (
      !revisionMatches(
        revision,
        intent,
        intent.args.path.mapping_id,
        access.user.id,
      )
    )
      throw new Error("revision_mismatch");
    const parent = await session.request(
      "mapping_detail_api_v1_device_mappings__mapping_id__get",
      { path: intent.args.path },
    );
    access.check();
    if (
      !parentMatches(parent, intent) ||
      parent.id !== revision.mapping_id ||
      parent.version < revision.version
    )
      throw new Error("scope_mismatch");
    return revision;
  } catch (problem) {
    return unknown(problem);
  }
}

export async function sendSegmentIntent(
  session: SessionController,
  intent: SegmentIntent,
): Promise<Segment> {
  const access = authority(session);
  const created = await session.request(
    "create_segment_api_v1_capture_segments_post",
    intent,
  );
  try {
    access.check();
    const matches = (row: Segment) =>
      row.tenant_id === access.user.tenant_id &&
      row.slug === intent.body.slug &&
      row.name === intent.body.name &&
      row.capture_scope === intent.body.capture_scope;
    if (!matches(created)) throw new Error("scope_mismatch");
    const actual = await session.request(
      "segment_detail_api_v1_capture_segments__segment_id__get",
      { path: { segment_id: created.id } },
    );
    access.check();
    if (
      !matches(actual) ||
      actual.id !== created.id ||
      actual.created_at !== created.created_at
    )
      throw new Error("scope_mismatch");
    return actual;
  } catch (problem) {
    return unknown(problem);
  }
}
