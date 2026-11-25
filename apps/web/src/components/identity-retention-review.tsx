"use client";

import { useState } from "react";
import { Archive01Icon } from "@hugeicons/core-free-icons";
import { identityReviewRead } from "./retention-intent";
import { checkedIdentityReview } from "./identity-retention-intent";
import type { ArchivedDeviceHeader } from "./device-erasure-intent";
import { IdentityRetentionApproval } from "./identity-retention-approval";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";
import { Facts, Reference } from "./investigation-common";

const stateLabel = {
  active: "Active inventory identity",
  archived: "Archived inventory identity",
  erased: "Inventory content cleared",
  registered: "Source registered",
  completion_recorded: "Source completion recorded",
  replay_fenced: "Replay closed by retention",
};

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
  deviceHeader,
}: {
  kind: "device" | "source";
  identityId: string;
  deviceHeader?: ArchivedDeviceHeader;
}) {
  const { state } = useSession();
  const [expanded, setExpanded] = useState(false);
  const review = useRetentionRead(
    identityReviewRead,
    { path: { kind, identity_id: identityId } },
    (value, tenant) =>
      checkedIdentityReview(value, tenant, { kind, identityId }),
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
      {expanded && (
        <section aria-label={label + " identity dependency review"}>
          {review.isFetching || review.isPending ? (
            <Loading text="Checking retained identity dependencies…" />
          ) : review.isError ? (
            <ErrorPanel
              error={review.error}
              retry={() => void review.refetch()}
            />
          ) : (
            <>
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
            </>
          )}
          <IdentityRetentionApproval
            scope={{ kind, identityId }}
            review={
              review.isSuccess && !review.isFetching ? review.data : undefined
            }
            refresh={() => void review.refetch()}
            deviceHeader={deviceHeader}
          />
        </section>
      )}
    </details>
  );
}
