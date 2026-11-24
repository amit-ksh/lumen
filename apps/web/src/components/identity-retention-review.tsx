"use client";

import { useState } from "react";
import { Archive01Icon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import { identityReviewRead, micros } from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";
import { Facts, Reference } from "./investigation-common";

const stateLabel = {
  active: "Active inventory identity",
  archived: "Archived inventory identity",
  registered: "Source registered",
  completion_recorded: "Source completion recorded",
  replay_fenced: "Replay closed by retention",
};

const MICROS_PER_DAY = BigInt(86_400_000_000);

const timingLabel = {
  policy_disabled: "Identity retention period is disabled",
  awaiting_archive: "Awaiting inventory archive",
  awaiting_finalization: "Awaiting source finalization",
  age_not_reached: "Identity retention period has not elapsed",
  age_reached: "Identity retention period has elapsed",
};

const dependencyLabel = {
  mapping_history: "Mapping history",
  baseline_history: "Baseline history",
  baseline_peer: "Approved baseline peer",
  event_evidence: "Retained event evidence",
  network_alert: "Network alerts",
  network_incident: "Network incidents",
  dns_evidence: "Synthetic DNS observations or alerts",
  passive_identity: "Passive identity observations, bindings or evaluations",
  external_import: "Imported attributes or binding suggestions (lab)",
  audit_history: "Identity audit history",
  completion: "Source completion receipt",
  ingest_batch: "Ingestion batch records",
  source_clock: "Source timing record",
  evaluation_work: "Evaluation work records",
  retention_run: "Source retention history",
  positive_expiry: "Positive-evidence expiry history",
};

export function IdentityRetentionReview({
  kind,
  identityId,
}: {
  kind: "device" | "source";
  identityId: string;
}) {
  const { state } = useSession();
  const [expanded, setExpanded] = useState(false);
  const review = useRetentionRead(
    identityReviewRead,
    { path: { kind, identity_id: identityId } },
    (value, tenant) => {
      const {
        status,
        policy_version,
        retention_days,
        age_basis_at,
        review_after,
      } = value.timing;
      const hasClock = status === "age_not_reached" || status === "age_reached";
      if (
        value.tenant_id !== tenant ||
        value.kind !== kind ||
        value.identity_id !== identityId ||
        (value.binding.status !== "awaiting_timing") !== hasClock ||
        (value.binding.status === "bound") !==
          (value.binding.review_sha256 !== null) ||
        (status === "policy_disabled") !== (retention_days === null) ||
        (retention_days !== null && policy_version === 0) ||
        (status === "awaiting_archive" &&
          (kind !== "device" || value.state !== "active")) ||
        (status === "awaiting_finalization" && kind !== "source") ||
        (hasClock && kind === "device" && value.state !== "archived") ||
        (hasClock && kind === "source" && value.state === "registered") ||
        (hasClock
          ? retention_days === null ||
            age_basis_at === null ||
            review_after === null ||
            micros(review_after) - micros(age_basis_at) !==
              BigInt(retention_days) * MICROS_PER_DAY
          : age_basis_at !== null || review_after !== null) ||
        new Set<string>(value.retained_dependencies).size !==
          value.retained_dependencies.length
      )
        throw new ApiFailure("invalid_response", "unknown");
      return value;
    },
    expanded,
    "identity-retention-review",
  );
  if (state.user?.role !== "admin") return null;
  const label = kind === "device" ? "Device" : "Source";

  return (
    <details
      className="historical-policy"
      onToggle={(event) => setExpanded(event.currentTarget.open)}
    >
      <summary>Review {kind} identity dependencies</summary>
      {expanded &&
        (review.isFetching || review.isPending ? (
          <Loading text="Checking retained identity dependencies…" />
        ) : review.isError ? (
          <ErrorPanel
            error={review.error}
            retry={() => void review.refetch()}
          />
        ) : (
          <section aria-label={label + " identity dependency review"}>
            <div className="retention-heading">
              <Icon icon={Archive01Icon} size={36} />
              <strong>{stateLabel[review.data.state]}</strong>
            </div>
            <Facts
              values={[
                ["Timing", timingLabel[review.data.timing.status]],
                ...(review.data.binding.review_sha256 !== null
                  ? [
                      [
                        "Review fingerprint",
                        <Reference
                          key="binding"
                          value={review.data.binding.review_sha256}
                        />,
                      ] as const,
                    ]
                  : []),
                ...(review.data.timing.retention_days !== null
                  ? [
                      [
                        "Period (days)",
                        review.data.timing.retention_days,
                      ] as const,
                    ]
                  : []),
                ...(review.data.timing.age_basis_at !== null
                  ? [
                      [
                        "Clock began",
                        <Time
                          key="basis"
                          value={review.data.timing.age_basis_at}
                        />,
                      ] as const,
                      [
                        "Period ends",
                        <Time
                          key="deadline"
                          value={review.data.timing.review_after}
                        />,
                      ] as const,
                    ]
                  : []),
              ]}
            />
            {review.data.binding.status === "scope_too_large" && (
              <p>The identity review exceeds the record limit.</p>
            )}
            {review.data.retained_dependencies.length ? (
              <ul aria-label="Retained identity dependencies">
                {review.data.retained_dependencies.map((dependency) => (
                  <li key={dependency}>{dependencyLabel[dependency]}</li>
                ))}
              </ul>
            ) : (
              <p>No retained references observed.</p>
            )}
          </section>
        ))}
    </details>
  );
}
