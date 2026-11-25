"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiFailure } from "../lib/api/client.ts";
import {
  epochPreviewRead,
  type EpochPreview,
} from "./audit-epoch-seal-intent.ts";
import { AuditEpochSealWorkflow } from "./audit-epoch-seal-workflow";
import { checkedAuditVerification } from "./audit-read.ts";
import { Facts, Reference } from "./investigation-common";
import { micros } from "./retention-intent.ts";
import { useSession } from "./session-provider";
import { Loading, Time } from "./ui";

const maxEntries = 10_000;
const maxDays = 3_650;
type Preview = EpochPreview;
type Dependencies = NonNullable<Preview["prefix"]>["dependencies"];
type RequestState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; preview: Preview };

const dependencyLabels = {
  investigation_history: "Investigation history records",
  identity_retention_approvals: "Identity retention approvals",
  device_erasures: "Device removal receipts",
  configuration_retention_approvals: "Configuration retention approvals",
  configuration_erasures: "Configuration removal receipts",
  positive_evidence_expiries: "Positive evidence expiry approvals",
  positive_evidence_erasure_runs: "Positive evidence removal runs",
  positive_erasure_chunks: "Positive evidence removal chunks",
  source_retention_events: "Source retention audit events",
  session_retention_events: "Session retention audit events",
  credential_retention_events: "Credential retention audit events",
  heartbeat_retention_events: "Heartbeat retention audit events",
  saved_filter_retention_events: "Saved filter retention audit events",
  investigation_hold_events: "Investigation hold audit events",
  investigation_retirement_events: "Investigation retirement audit events",
} satisfies Record<keyof Dependencies, string>;

function checkedPreview(preview: Preview, tenant: string, days: number) {
  const { verification, prefix, first_ineligible_sequence } = preview;
  checkedAuditVerification(verification, tenant, maxEntries);
  const fail = () => {
    throw new ApiFailure("invalid_response", "unknown");
  };
  const cutoff = micros(preview.cutoff);
  if (
    preview.retention_days !== days ||
    micros(verification.checked_at) - cutoff !==
      BigInt(days) * BigInt(86_400_000_000)
  )
    fail();
  if (verification.status !== "verified") {
    if (
      prefix !== null ||
      first_ineligible_sequence !== null ||
      preview.seal_plan_sha256 !== null ||
      preview.seal_execution_available
    )
      fail();
    return preview;
  }

  const through = prefix ? BigInt(prefix.through_sequence) : BigInt(0);
  const head = BigInt(verification.head_sequence);
  if (
    through > head ||
    (prefix &&
      (through < BigInt(1) ||
        micros(prefix.latest_occurred_at) > cutoff ||
        Object.values(prefix.dependencies).some(
          (count) => !Number.isSafeInteger(count) || count < 0,
        ) ||
        (through === head && prefix.through_hash !== verification.head_hash)))
  )
    fail();
  const firstIneligible = through < head ? String(through + BigInt(1)) : null;
  if (
    first_ineligible_sequence !== firstIneligible ||
    (preview.seal_execution_available && preview.seal_plan_sha256 === null) ||
    (preview.seal_plan_sha256 !== null) !==
      (prefix !== null && head < BigInt(10_000))
  )
    fail();
  return preview;
}

export function AuditEpochPreview() {
  const { state } = useSession();
  return (
    <EpochPreviewWorkspace
      key={state.epoch + ":" + state.user?.tenant_id + ":" + state.user?.id}
    />
  );
}

function EpochPreviewWorkspace() {
  const { session } = useSession();
  const [days, setDays] = useState("30");
  const [validation, setValidation] = useState("");
  const [request, setRequest] = useState<RequestState>({ status: "idle" });
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  function clearPreview() {
    active.current?.abort();
    active.current = null;
    setRequest({ status: "idle" });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const authority = session.getSnapshot();
    if (active.current || authority.status !== "ready" || !authority.user)
      return;
    if (authority.user.role !== "admin") return;
    const retentionDays = Number(days);
    if (
      !Number.isInteger(retentionDays) ||
      retentionDays < 1 ||
      retentionDays > maxDays
    ) {
      setValidation("Enter a whole number from 1 to 3650 days.");
      return;
    }

    const { epoch, user } = authority;
    const controller = new AbortController();
    active.current = controller;
    setValidation("");
    setRequest({ status: "loading" });
    function current() {
      const latest = session.getSnapshot();
      return (
        !controller.signal.aborted &&
        latest.status === "ready" &&
        latest.epoch === epoch &&
        latest.user?.id === user.id &&
        latest.user?.tenant_id === user.tenant_id &&
        latest.user.role === "admin"
      );
    }
    try {
      const response = await session.request(
        epochPreviewRead,
        { query: { retention_days: retentionDays, max_entries: maxEntries } },
        controller.signal,
      );
      if (current()) {
        const preview = checkedPreview(response, user.tenant_id, retentionDays);
        setRequest({ status: "ready", preview });
      }
    } catch (error) {
      if (current())
        setRequest({
          status: "error",
          message:
            error instanceof ApiFailure
              ? error.message
              : "The preview could not be verified.",
        });
    } finally {
      if (active.current === controller) active.current = null;
    }
  }

  return (
    <section className="panel audit-controls" aria-label="Audit epoch preview">
      <details className="audit-disclosure">
        <summary>Preview an audit epoch · Read-only</summary>
        <p>
          Check up to 10,000 entries and see how much of the audit chain meets
          the selected age. The preview uses the recorded local head and reports
          linked history for the eligible prefix.
        </p>
        <form onSubmit={(event) => void submit(event)}>
          <label htmlFor="epoch-retention-days">Minimum entry age (days)</label>
          <input
            id="epoch-retention-days"
            type="number"
            required
            min={1}
            max={maxDays}
            step={1}
            value={days}
            aria-describedby="epoch-age-range"
            aria-invalid={validation ? true : undefined}
            disabled={request.status === "loading"}
            onInvalid={() =>
              setValidation("Enter a whole number from 1 to 3650 days.")
            }
            onChange={(event) => {
              setDays(event.target.value);
              setValidation("");
              setRequest({ status: "idle" });
            }}
          />
          <p
            className={validation ? "form-notice" : "small"}
            id="epoch-age-range"
            role={validation ? "alert" : undefined}
          >
            {validation || "Whole days, from 1 to 3650."}
          </p>
          <div className="case-actions">
            <button className="button" disabled={request.status === "loading"}>
              Run read-only epoch preview
            </button>
          </div>
        </form>
        {validation ? null : request.status === "idle" ? (
          <p className="form-notice">
            No epoch preview requested for this age.
          </p>
        ) : request.status === "loading" ? (
          <Loading text="Checking the local audit chain and linked history…" />
        ) : request.status === "error" ? (
          <p className="form-notice" role="alert">
            Audit epoch preview is unavailable. {request.message}
          </p>
        ) : (
          <EpochResult value={request.preview} />
        )}
      </details>
      <AuditEpochSealWorkflow
        preview={request.status === "ready" ? request.preview : undefined}
        clearPreview={clearPreview}
      />
    </section>
  );
}

function EpochResult({ value }: { value: Preview }) {
  const { verification, prefix } = value;
  const dependencies = prefix
    ? (Object.keys(dependencyLabels) as (keyof Dependencies)[])
        .filter((key) => prefix.dependencies[key] > 0)
        .map(
          (key) => [dependencyLabels[key], prefix.dependencies[key]] as const,
        )
    : [];
  const title =
    verification.status === "invalid"
      ? "Audit chain integrity check failed"
      : verification.status === "incomplete"
        ? "Audit chain check incomplete"
        : prefix
          ? "Verified age-eligible audit prefix"
          : "No age-eligible audit prefix";
  return (
    <section
      className="audit-check-result"
      aria-label="Audit epoch preview result"
      role="status"
    >
      <h2>{title}</h2>
      {verification.status === "invalid" && (
        <p>
          The recorded chain is inconsistent. Investigate local audit storage.
        </p>
      )}
      {verification.status === "incomplete" && (
        <p>The recorded head exceeds the verification bound.</p>
      )}
      {verification.status === "verified" && !prefix && (
        <p>There are no leading audit entries at or before this cutoff.</p>
      )}
      <Facts
        values={[
          ["Minimum entry age (days)", value.retention_days],
          ["Age cutoff", <Time key="cutoff" value={value.cutoff} />],
          [
            "Checked at",
            <Time key="checked" value={verification.checked_at} />,
          ],
          ["Entries checked", verification.checked_count],
          ["Verification bound", verification.max_entries],
          ["Recorded head sequence", verification.head_sequence],
          [
            "Recorded head hash",
            <Reference key="head" value={verification.head_hash} />,
          ],
          ...(verification.failure_code
            ? ([["Result code", verification.failure_code]] as const)
            : []),
          ...(value.first_ineligible_sequence
            ? ([
                ["First too-recent sequence", value.first_ineligible_sequence],
              ] as const)
            : []),
        ]}
      />
      {prefix && (
        <>
          <Facts
            values={[
              ["Eligible through sequence", prefix.through_sequence],
              [
                "Eligible through hash",
                <Reference key="through" value={prefix.through_hash} />,
              ],
              [
                "Latest eligible entry",
                <Time key="latest" value={prefix.latest_occurred_at} />,
              ],
            ]}
          />
          <h3>Linked history in the eligible prefix</h3>
          {dependencies.length ? (
            <Facts values={dependencies} />
          ) : (
            <p>No linked history was found in the reviewed prefix.</p>
          )}
        </>
      )}
    </section>
  );
}
