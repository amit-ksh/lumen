"use client";

import { useState } from "react";
import { Archive01Icon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import { identityReviewRead } from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading } from "./ui";

const stateLabel = {
  active: "Active inventory identity",
  archived: "Archived inventory identity",
  registered: "Source registered",
  completion_recorded: "Source completion recorded",
  replay_fenced: "Replay closed by retention",
};

const dependencyLabel = {
  mapping_history: "Mapping history",
  baseline_history: "Baseline history",
  baseline_peer: "Approved baseline peer",
  event_evidence: "Retained event evidence",
  network_alert: "Network alerts",
  network_incident: "Network incidents",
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
      if (
        value.tenant_id !== tenant ||
        value.kind !== kind ||
        value.identity_id !== identityId ||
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
