"use client";

import { useState } from "react";
import { Archive01Icon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client";
import { Facts } from "./investigation-common";
import { configurationReviewRead } from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

const timingLabel = {
  policy_disabled: "Configuration retention period is disabled",
  awaiting_supersession: "Awaiting effective supersession",
  age_not_reached: "Retention period has not elapsed",
  age_reached: "Retention period has elapsed",
};

export function ConfigurationRetentionReview({
  kind,
  parentId,
  revisionId,
  deviceId,
  segmentId,
  version,
}: {
  kind: "baseline" | "mapping";
  parentId: string;
  revisionId: string;
  deviceId: string;
  segmentId: string;
  version: number;
}) {
  const { state } = useSession();
  const [expanded, setExpanded] = useState(false);
  const review = useRetentionRead(
    configurationReviewRead,
    { path: { kind, revision_id: revisionId } },
    (value, tenant) => {
      const timing = value.timing;
      const hasAge =
        timing.status === "age_not_reached" || timing.status === "age_reached";
      const hasDependency =
        value.has_retained_events ||
        value.has_identity_candidates ||
        value.has_truncated_candidate_evidence ||
        value.has_overlapping_source ||
        value.overlapping_reviewed_fixtures > 0;
      if (
        value.tenant_id !== tenant ||
        value.kind !== kind ||
        value.parent_id !== parentId ||
        value.revision_id !== revisionId ||
        value.device_id !== deviceId ||
        value.capture_segment_id !== segmentId ||
        value.version !== version ||
        value.published_version < version ||
        (timing.retention_days === null) !==
          (timing.status === "policy_disabled") ||
        (timing.retention_days !== null && timing.policy_version < 1) ||
        hasAge !== (timing.age_basis_at !== null) ||
        hasAge !== (timing.review_after !== null) ||
        (hasAge && !hasDependency) !== (timing.review_sha256 !== null) ||
        (hasAge && value.selected_now)
      )
        throw new ApiFailure("invalid_response", "unknown");
      return value;
    },
    expanded,
    "configuration-retention-review",
  );
  if (state.user?.role !== "admin") return null;

  return (
    <details onToggle={(event) => setExpanded(event.currentTarget.open)}>
      <summary>
        Review {kind} revision v{version} retention
      </summary>
      {expanded &&
        (review.isFetching || review.isPending ? (
          <Loading text="Checking configuration dependencies…" />
        ) : review.isError ? (
          <ErrorPanel
            error={review.error}
            retry={() => void review.refetch()}
          />
        ) : (
          <section aria-label={`${kind} revision v${version} retention review`}>
            <div className="retention-heading">
              <Icon icon={Archive01Icon} size={36} />
              <h4>Configuration dependencies</h4>
            </div>
            <Facts
              values={[
                [
                  "Publication head",
                  review.data.version === review.data.published_version
                    ? "This revision"
                    : `Version ${review.data.published_version}`,
                ],
                [
                  "Source-time selection window",
                  review.data.selection_window ? (
                    <span key="window">
                      <Time value={review.data.selection_window.start} />
                      {review.data.selection_window.until && (
                        <>
                          {" "}
                          to before{" "}
                          <Time value={review.data.selection_window.until} />
                        </>
                      )}
                    </span>
                  ) : (
                    "No selection window"
                  ),
                ],
                [
                  "Highest applicable version now",
                  review.data.selected_now ? "Yes" : "No",
                ],
                ["Retention timing", timingLabel[review.data.timing.status]],
                ["Retention policy version", review.data.timing.policy_version],
                ...(review.data.timing.retention_days !== null
                  ? ([
                      [
                        "Retention period (days)",
                        review.data.timing.retention_days,
                      ],
                    ] as const)
                  : []),
                ...(review.data.timing.review_after
                  ? ([
                      [
                        "Retention clock began",
                        <Time
                          key="basis"
                          value={review.data.timing.age_basis_at}
                        />,
                      ],
                      [
                        "Period ends",
                        <Time
                          key="deadline"
                          value={review.data.timing.review_after}
                        />,
                      ],
                    ] as const)
                  : []),
                [
                  "Retained event reference",
                  review.data.has_retained_events ? "Present" : "None observed",
                ],
                ...(kind === "mapping"
                  ? ([
                      [
                        "Stored identity candidate",
                        review.data.has_identity_candidates
                          ? "Present"
                          : "None observed",
                      ],
                      [
                        "Truncated identity evidence",
                        review.data.has_truncated_candidate_evidence
                          ? "Possible historical candidate"
                          : "None observed",
                      ],
                    ] as const)
                  : []),
                [
                  "Unexpired registered source overlaps",
                  review.data.has_overlapping_source ? "Yes" : "None observed",
                ],
                [
                  "Reviewed fixture time ranges that overlap",
                  review.data.overlapping_reviewed_fixtures,
                ],
              ]}
            />
            <p className="small">
              Removal requires separate retention approval.
            </p>
          </section>
        ))}
    </details>
  );
}
