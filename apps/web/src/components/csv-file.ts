import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import * as validators from "../lib/api/generated/validators.cjs";

type Operation = "prepare_export_api_v1_exports_post";
export type CsvSelection = Inputs[Operation]["body"];
export type CsvRecord = CsvSelection["records"][number];
export type CsvResource = CsvSelection["resource"];
export type CsvFile = Outputs[Operation];

const columns = {
  events:
    "data_scope,id,observed_at,received_at,snapshot_at,source_type,clock_basis,fixture_id,sensor_id,capture_segment_id,source_session_id,origin_ip,responder_ip,origin_port,responder_port,transport,connection_state,time_quality,identity_status,identity_method,identity_confidence,device_id,baseline_reason",
  incidents:
    "data_scope,kind,id,title,summary,status,version,assigned_user_id,resolved_at,resolution_reason,created_at,updated_at,first_seen_at,last_seen_at,time_basis,severity_max,alert_count",
} as const;
export const csvKey = (record: CsvRecord) => record.kind + ":" + record.id;

export function csvSelection(
  resource: CsvResource,
  records: readonly CsvRecord[],
): CsvSelection {
  if (
    !validators.request_prepare_export_api_v1_exports_post({
      body: { resource, records },
    })
  )
    throw new ApiFailure("invalid_request", "not_sent");
  const normalized = records.map(({ kind, id }) => ({
    kind,
    id: id.toLowerCase(),
  }));
  if (
    new Set(normalized.map(csvKey)).size !== normalized.length ||
    normalized.some((row) => (row.kind === "event") !== (resource === "events"))
  )
    throw new ApiFailure("invalid_request", "not_sent");
  return { resource, records: normalized };
}

export async function csvBytes(
  file: CsvFile,
  selection: CsvSelection,
): Promise<Uint8Array<ArrayBuffer>> {
  const reject = () => {
    throw new ApiFailure("invalid_response", "unknown");
  };
  if (!validators.response_prepare_export_api_v1_exports_post(file)) reject();
  if (
    file.resource !== selection.resource ||
    file.filename !== "mediguard-" + selection.resource + ".csv" ||
    file.row_count !== selection.records.length ||
    file.records.length !== selection.records.length ||
    file.records.some(
      (row, index) => csvKey(row) !== csvKey(selection.records[index]),
    ) ||
    /[\uD800-\uDFFF]/u.test(file.csv_content)
  )
    reject();
  const header =
    "\ufeff" +
    columns[selection.resource]
      .split(",")
      .map((name) => '"' + name + '"')
      .join(",") +
    "\r\n";
  const bytes = new TextEncoder().encode(file.csv_content);
  if (
    bytes.byteLength !== file.byte_length ||
    !file.csv_content.startsWith(header) ||
    !file.csv_content.endsWith("\r\n")
  )
    reject();
  const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
    .map((part) => part.toString(16).padStart(2, "0"))
    .join("");
  if (hash !== file.content_sha256) reject();
  return bytes;
}
