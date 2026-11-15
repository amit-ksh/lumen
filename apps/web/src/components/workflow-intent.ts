import type { Inputs } from "../lib/api/client.ts";
import type { SessionController } from "../lib/session.ts";
import type { AlertRef, Incident, Receipt } from "./investigation-common";

export type WorkflowAction =
  | { type: "create" }
  | { type: "note" }
  | { type: "attach" }
  | { type: "assign" }
  | { type: "status"; status: "open" | "under_review" | "resolved" }
  | { type: "reopen" };

type WriteOperation =
  | "create_incident_api_v1_incidents_post"
  | "add_note_api_v1_incidents__incident_id__notes_post"
  | "attach_alert_api_v1_incidents__incident_id__alerts_post"
  | "assign_incident_api_v1_incidents__incident_id__assignment_patch"
  | "change_status_api_v1_incidents__incident_id__status_patch"
  | "reopen_incident_api_v1_incidents__incident_id__reopen_post";

export type WorkflowIntent = {
  [K in WriteOperation]: { operation: K; args: Inputs[K] };
}[WriteOperation];

export class DraftValidation extends Error {
  readonly field: string;
  constructor(field: string, message: string) {
    super(message);
    this.name = "DraftValidation";
    this.field = field;
  }
}

export function normalizeWorkflowText(input: string) {
  // Preserve API whitespace semantics and avoid backtracking on long drafts.
  const value = input.replace(/\r\n/g, "\n").normalize("NFC");
  const whitespace = /\p{White_Space}/u;
  let start = 0;
  let end = value.length;
  while (start < end && whitespace.test(value.charAt(start))) start++;
  while (end > start && whitespace.test(value.charAt(end - 1))) end--;
  return value.slice(start, end);
}

function text(
  form: FormData,
  field: string,
  min: number,
  max: number,
  multiline = false,
) {
  const input = form.get(field);
  if (typeof input !== "string" || !input.isWellFormed())
    throw new DraftValidation(field, "Use valid plain text.");
  const value = normalizeWorkflowText(input);
  const length = [...value].length;
  const controls = multiline
    ? /[\u0000-\u0008\u000B-\u001F\u007F]/
    : /[\u0000-\u001F\u007F]/;
  if (length < min || length > max)
    throw new DraftValidation(
      field,
      "Use " + min + "–" + max + " characters after text normalization.",
    );
  if (controls.test(value))
    throw new DraftValidation(
      field,
      multiline
        ? "Use plain text; line breaks and tabs are allowed."
        : "Use one paragraph of readable text.",
    );
  if (new TextEncoder().encode(value).byteLength > max * 4)
    throw new DraftValidation(field, "The text is too large to save.");
  return value;
}

export function buildIntent(
  action: WorkflowAction,
  operationId: string,
  target: Incident | undefined,
  form: FormData,
  selection: { alert?: AlertRef; assignee?: string | null } = {},
): WorkflowIntent {
  if (action.type === "create")
    return {
      operation: "create_incident_api_v1_incidents_post",
      args: {
        body: {
          operation_id: operationId,
          title: text(form, "title", 3, 120),
          summary: text(form, "summary", 10, 600, true),
        },
      },
    };
  if (!target) throw new Error("Investigation target is required");
  const path = { incident_id: target.id };
  const query = { kind: target.kind };
  const base = { operation_id: operationId, expected_version: target.version };
  if (action.type === "note") {
    const format = form.get("body_format") ?? "plain_text";
    if (format !== "plain_text" && format !== "markdown")
      throw new DraftValidation(
        "body_format",
        "Choose Plain text or Markdown.",
      );
    return {
      operation: "add_note_api_v1_incidents__incident_id__notes_post",
      args: {
        path,
        query,
        body: {
          ...base,
          body: text(form, "body", 1, 4000, true),
          ...(format === "markdown" ? { body_format: format } : {}),
        },
      },
    };
  }
  const rationale = text(form, "rationale", 10, 500);
  if (action.type === "attach") {
    if (target.kind !== "manual")
      throw new DraftValidation(
        "alert",
        "Choose a manual investigation for explicit attachments.",
      );
    if (!selection.alert)
      throw new DraftValidation("alert", "Choose the alert to attach.");
    return {
      operation: "attach_alert_api_v1_incidents__incident_id__alerts_post",
      args: {
        path,
        query,
        body: {
          ...base,
          rationale,
          alert_kind: selection.alert.kind,
          alert_id: selection.alert.id,
        },
      },
    };
  }
  if (action.type === "assign") {
    if (selection.assignee === undefined)
      throw new DraftValidation(
        "assignee",
        "Choose a person or explicitly choose Unassigned.",
      );
    return {
      operation:
        "assign_incident_api_v1_incidents__incident_id__assignment_patch",
      args: {
        path,
        query,
        body: { ...base, rationale, assigned_user_id: selection.assignee },
      },
    };
  }
  if (action.type === "reopen")
    return {
      operation: "reopen_incident_api_v1_incidents__incident_id__reopen_post",
      args: { path, query, body: { ...base, rationale } },
    };
  return {
    operation: "change_status_api_v1_incidents__incident_id__status_patch",
    args: { path, query, body: { ...base, rationale, status: action.status } },
  };
}

export class ReceiptMismatch extends Error {
  constructor() {
    super("Acknowledgement does not match the original human action");
    this.name = "ReceiptMismatch";
  }
}
const actionForOperation: Record<WriteOperation, Receipt["action"]> = {
  create_incident_api_v1_incidents_post: "created",
  add_note_api_v1_incidents__incident_id__notes_post: "noted",
  attach_alert_api_v1_incidents__incident_id__alerts_post: "attached",
  assign_incident_api_v1_incidents__incident_id__assignment_patch: "assigned",
  change_status_api_v1_incidents__incident_id__status_patch: "status_changed",
  reopen_incident_api_v1_incidents__incident_id__reopen_post: "reopened",
};
export async function sendIntent(
  session: Pick<SessionController, "request">,
  intent: WorkflowIntent,
) {
  let receipt: Receipt;
  switch (intent.operation) {
    case "create_incident_api_v1_incidents_post":
      receipt = await session.request(
        "create_incident_api_v1_incidents_post",
        intent.args,
      );
      break;
    case "add_note_api_v1_incidents__incident_id__notes_post":
      receipt = await session.request(
        "add_note_api_v1_incidents__incident_id__notes_post",
        intent.args,
      );
      break;
    case "attach_alert_api_v1_incidents__incident_id__alerts_post":
      receipt = await session.request(
        "attach_alert_api_v1_incidents__incident_id__alerts_post",
        intent.args,
      );
      break;
    case "assign_incident_api_v1_incidents__incident_id__assignment_patch":
      receipt = await session.request(
        "assign_incident_api_v1_incidents__incident_id__assignment_patch",
        intent.args,
      );
      break;
    case "change_status_api_v1_incidents__incident_id__status_patch":
      receipt = await session.request(
        "change_status_api_v1_incidents__incident_id__status_patch",
        intent.args,
      );
      break;
    case "reopen_incident_api_v1_incidents__incident_id__reopen_post":
      receipt = await session.request(
        "reopen_incident_api_v1_incidents__incident_id__reopen_post",
        intent.args,
      );
      break;
  }
  const matches =
    receipt.operation_id === intent.args.body.operation_id &&
    receipt.action === actionForOperation[intent.operation] &&
    (intent.operation === "create_incident_api_v1_incidents_post"
      ? receipt.kind === "manual" && receipt.resulting_version === 1
      : receipt.kind === intent.args.query.kind &&
        receipt.incident_id === intent.args.path.incident_id &&
        receipt.resulting_version === intent.args.body.expected_version + 1);
  if (!matches) throw new ReceiptMismatch();
  return receipt;
}
