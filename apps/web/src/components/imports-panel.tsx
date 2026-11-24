"use client";

import { useRef, useState, type FormEvent } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";

type Preview = Outputs["preview_import_api_v1_imports_post"];
type Kind = Preview["kind"];
const MAX_CHARS = 200_000;
const kinds: { value: Kind; label: string; columns: string }[] = [
  {
    value: "cmms_assets",
    label: "CMMS assets",
    columns: "asset_tag, model, location_label",
  },
  {
    value: "nac_endpoints",
    label: "NAC endpoints",
    columns: "mac (02: prefix), ip, segment, posture",
  },
  {
    value: "lldp_neighbors",
    label: "LLDP neighbors",
    columns: "asset_tag, neighbor_chassis, neighbor_port",
  },
];
const outcomes: Record<Preview["entries"][number]["outcome"], string> = {
  add: "New",
  change: "Changed",
  unchanged: "Unchanged",
  unmatched_device: "No matching device",
  unmatched_segment: "No matching segment",
  device_archived: "Device archived",
  duplicate_device: "Repeats another row",
};
const suggestions: Record<Preview["entries"][number]["suggestion"], string> = {
  none: "",
  new: "Suggestion will be created",
  pending: "Suggestion already pending",
  already_bound: "Already bound",
};
const SCOPE = "Local lab only; external gate open.";

/**
 * Administrator import wizard for synthetic CMMS, NAC and LLDP files (F11): choose a file, review
 * the dry-run diff, then apply. Every value comes from an uploaded file and is rendered as text.
 * NAC rows only ever create suggestions; an administrator approves each one separately.
 */
export function ImportsPanel() {
  const { session, state } = useSession();
  const admin = state.user?.role === "admin";
  const [kind, setKind] = useState<Kind>("cmms_assets");
  const [preview, setPreview] = useState<Preview>();
  const [applied, setApplied] = useState(false);
  const [appliedCount, setAppliedCount] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  const [notice, setNotice] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const recent = useResource(
    "import_batches_api_v1_imports_get",
    { query: { limit: 5 } },
    admin,
    "imports",
  );
  if (!admin) return null;
  const step = applied ? 3 : preview ? 2 : 1;
  async function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const chosen = file.current?.files?.[0];
    setFailure(undefined);
    setNotice("");
    if (!chosen) {
      setNotice("Choose a CSV or JSON file first.");
      return;
    }
    if (chosen.size > MAX_CHARS * 4) {
      setNotice(
        "The file is too large. Imports are limited to 200,000 characters.",
      );
      return;
    }
    const content = await chosen.text();
    if (content.length > MAX_CHARS) {
      setNotice(
        "The file is too large. Imports are limited to 200,000 characters.",
      );
      return;
    }
    setBusy(true);
    try {
      const result = await session.request(
        "preview_import_api_v1_imports_post",
        {
          body: {
            kind,
            format: chosen.name.toLowerCase().endsWith(".json")
              ? "json"
              : "csv",
            content,
          },
        },
      );
      setPreview(result);
      setApplied(result.status === "applied");
      if (result.duplicate)
        setNotice(
          result.status === "applied"
            ? "This exact file was already applied; nothing more will be written."
            : "This exact file was already uploaded; showing its current diff.",
        );
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  async function apply() {
    if (busy || !preview) return;
    setBusy(true);
    setFailure(undefined);
    try {
      const result = await session.request(
        "apply_import_api_v1_imports__batch_id__apply_post",
        { path: { batch_id: preview.id } },
      );
      setPreview({ ...result, duplicate: preview.duplicate });
      setApplied(true);
      setAppliedCount((count) => count + 1);
      setNotice("Import applied.");
      await recent.refetch();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  function restart() {
    setPreview(undefined);
    setApplied(false);
    setNotice("");
    setFailure(undefined);
    if (file.current) file.current.value = "";
  }
  const selected = kinds.find((item) => item.value === kind) ?? kinds[0];
  return (
    <section className="dns-settings" aria-labelledby="imports-heading">
      <h2 id="imports-heading">
        Asset, NAC and LLDP imports (synthetic files)
      </h2>
      <p>
        {SCOPE} Upload a versioned CSV or JSON file with synthetic values. There
        is no vendor connection, no patient or person field, and nothing is
        applied until you review the diff. Imported values are descriptive
        context with a stated source and confidence; they never change which
        device an address belongs to.
      </p>
      <ol className="wizard-steps" aria-label="Import steps">
        {["Choose a file", "Review the diff", "Applied"].map((label, index) => (
          <li
            key={label}
            aria-current={step === index + 1 ? "step" : undefined}
          >
            {index + 1}. {label}
          </li>
        ))}
      </ol>
      {!preview && (
        <form className="form-grid" onSubmit={(event) => void check(event)}>
          <label>
            File type
            <select
              name="kind"
              value={kind}
              onChange={(event) => setKind(event.target.value as Kind)}
            >
              {kinds.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <p className="small">
            Expected columns: <code>{selected.columns}</code>. Contract version
            1; up to 500 rows.
          </p>
          <label>
            Synthetic file (.csv or .json)
            <input
              ref={file}
              type="file"
              name="file"
              accept=".csv,.json,text/csv,application/json"
            />
          </label>
          <div className="record-tags">
            <button className="button" disabled={busy}>
              {busy ? "Checking…" : "Check file (dry run)"}
            </button>
          </div>
        </form>
      )}
      {preview && (
        <div>
          <h3>{applied ? "Applied" : "Dry-run diff"}</h3>
          <p role="status">
            <strong>{preview.summary.rows}</strong> rows · {preview.summary.add}{" "}
            new · {preview.summary.change} changed · {preview.summary.unchanged}{" "}
            unchanged · {preview.summary.unmatched} not matched ·{" "}
            {preview.summary.suggestions_new} binding suggestions
          </p>
          <ul className="policy-list" aria-label="Rows in this file">
            {preview.entries.map((entry) => (
              <li key={entry.row}>
                <span>
                  Row {entry.row} · <bdi className="mono">{entry.key}</bdi>
                </span>
                <span>
                  {outcomes[entry.outcome]}
                  {suggestions[entry.suggestion]
                    ? " · " + suggestions[entry.suggestion]
                    : ""}
                </span>
                {entry.changes.map((change) => (
                  <span
                    className="small"
                    key={change.attribute + change.qualifier}
                  >
                    {change.attribute}
                    {change.qualifier && (
                      <>
                        {" "}
                        (<bdi>{change.qualifier}</bdi>)
                      </>
                    )}
                    :{" "}
                    {change.old_value !== null && (
                      <>
                        <bdi>{change.old_value}</bdi>
                        {" → "}
                      </>
                    )}
                    <bdi>{change.new_value}</bdi>
                  </span>
                ))}
              </li>
            ))}
          </ul>
          {preview.summary.suggestions_new > 0 && !applied && (
            <p className="small">
              NAC rows create suggestions only. Nothing is bound until an
              administrator approves each one below.
            </p>
          )}
          <div className="record-tags">
            {!applied && (
              <button
                className="button"
                disabled={busy}
                onClick={() => void apply()}
              >
                {busy ? "Applying…" : "Apply import"}
              </button>
            )}
            <button className="text-button" type="button" onClick={restart}>
              {applied ? "Import another file" : "Start over"}
            </button>
          </div>
        </div>
      )}
      {notice && <p role="status">{notice}</p>}
      {failure instanceof ApiFailure && failure.code === "invalid_request" ? (
        <div className="action-error" role="alert">
          <strong>The file was not accepted.</strong>
          <p>
            Nothing was stored. Check that the columns match the contract, that
            there are at most 500 rows, that every hardware address begins with
            02: and that no person or patient column is present.
          </p>
        </div>
      ) : (
        failure !== undefined &&
        failure instanceof ApiFailure && <ActionError error={failure} />
      )}
      <RecentImports recent={recent} />
      <SuggestionList applied={appliedCount} />
    </section>
  );
}

function RecentImports({
  recent,
}: {
  recent: ReturnType<typeof useResource<"import_batches_api_v1_imports_get">>;
}) {
  const { session } = useSession();
  const [error, setError] = useState<unknown>();
  async function download(id: string) {
    setError(undefined);
    try {
      const exported = await session.request(
        "export_import_api_v1_imports__batch_id__export_get",
        { path: { batch_id: id } },
      );
      const url = URL.createObjectURL(
        new Blob([exported.csv_content], { type: exported.media_type }),
      );
      const link = document.createElement("a");
      try {
        link.href = url;
        link.download = exported.filename;
        document.body.append(link);
        link.click();
      } finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 0);
      }
    } catch (failure) {
      setError(failure);
    }
  }
  return (
    <>
      <h3>Recent imports</h3>
      {recent.isPending ? (
        <Loading text="Loading imports…" />
      ) : recent.isError ? (
        <ErrorPanel error={recent.error} retry={() => void recent.refetch()} />
      ) : !recent.data.items.length ? (
        <p>No file has been imported.</p>
      ) : (
        <ul className="policy-list">
          {recent.data.items.map((item) => (
            <li key={item.id}>
              <span>
                {kinds.find((entry) => entry.value === item.kind)?.label} ·{" "}
                {item.row_count} rows · <Time value={item.created_at} />
              </span>
              <span>
                {item.status === "applied" ? "Applied" : "Not applied"}
              </span>
              <button
                className="button secondary"
                onClick={() => void download(item.id)}
                aria-label={`Download CSV, ${kinds.find((entry) => entry.value === item.kind)?.label}, ${item.row_count} rows`}
              >
                Download CSV
              </button>
            </li>
          ))}
        </ul>
      )}
      {error !== undefined && error instanceof ApiFailure && (
        <ActionError error={error} />
      )}
      <p className="small">
        Downloads prefix every cell so a spreadsheet reads it as text.
      </p>
    </>
  );
}

function SuggestionList({ applied }: { applied: number }) {
  const { session } = useSession();
  const pending = useResource(
    "binding_suggestions_api_v1_binding_suggestions_get",
    { query: { status: "pending", limit: 20 } },
    true,
    "binding-suggestions-" + applied,
  );
  const [choice, setChoice] = useState<{
    id: string;
    action: "approve" | "reject";
  }>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  async function decide(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!choice || busy) return;
    const rationale = String(
      new FormData(event.currentTarget).get("rationale") ?? "",
    ).trim();
    if (rationale.length < 10) {
      setFailure(new ApiFailure("invalid_request", "not_sent"));
      return;
    }
    setBusy(true);
    setFailure(undefined);
    try {
      await session.request(
        choice.action === "approve"
          ? "approve_binding_suggestion_api_v1_binding_suggestions__suggestion_id__approve_post"
          : "reject_binding_suggestion_api_v1_binding_suggestions__suggestion_id__reject_post",
        { path: { suggestion_id: choice.id }, body: { rationale } },
      );
      setChoice(undefined);
      await pending.refetch();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h3>Pending binding suggestions</h3>
      <p className="small">
        A suggestion has no effect until you approve it. Approval creates an
        ordinary hardware binding that starts now; rejection changes nothing.
      </p>
      {pending.isPending ? (
        <Loading text="Loading suggestions…" />
      ) : pending.isError ? (
        <ErrorPanel
          error={pending.error}
          retry={() => void pending.refetch()}
        />
      ) : !pending.data.items.length ? (
        <p>No binding suggestion is waiting.</p>
      ) : (
        <ul className="policy-list">
          {pending.data.items.map((item) => (
            <li key={item.id}>
              <span>
                <bdi className="mono">{item.mac}</bdi> at{" "}
                <span className="endpoint">{item.ip}</span>
              </span>
              <span className="break-id small">Device {item.device_id}</span>
              <button
                className="button secondary"
                onClick={() => setChoice({ id: item.id, action: "approve" })}
                aria-label={`Approve suggestion for ${item.mac}`}
              >
                Approve
              </button>
              <button
                className="text-button"
                onClick={() => setChoice({ id: item.id, action: "reject" })}
                aria-label={`Reject suggestion for ${item.mac}`}
              >
                Reject
              </button>
            </li>
          ))}
        </ul>
      )}
      {choice && (
        <form className="form-grid" onSubmit={(event) => void decide(event)}>
          <label>
            Rationale for{" "}
            {choice.action === "approve" ? "approval" : "rejection"}
            <input name="rationale" maxLength={500} autoComplete="off" />
          </label>
          <div className="record-tags">
            <button className="button" disabled={busy}>
              Confirm {choice.action === "approve" ? "approval" : "rejection"}
            </button>
            <button
              type="button"
              className="text-button"
              onClick={() => setChoice(undefined)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
      {failure !== undefined && failure instanceof ApiFailure && (
        <ActionError error={failure} />
      )}
    </>
  );
}
