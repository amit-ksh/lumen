"use client";

import { useState } from "react";
import {
  checkedIdentityErasurePlan,
  deviceClearLabels,
  identityErasurePlanRead,
} from "./identity-erasure-intent";
import type { ArchivedDeviceHeader } from "./device-erasure-intent";
import { DeviceErasureControl } from "./device-erasure-workflow";
import type { IdentityReceipt } from "./identity-retention-intent";
import { Facts, Reference } from "./investigation-common";
import { useRetentionRead } from "./retention-query";
import { ErrorPanel, Loading } from "./ui";

export function IdentityErasurePreview({
  receipt,
  deviceHeader,
}: {
  receipt: IdentityReceipt;
  deviceHeader?: ArchivedDeviceHeader;
}) {
  const [expanded, setExpanded] = useState(false);
  const plan = useRetentionRead(
    identityErasurePlanRead,
    { path: { operation_id: receipt.id } },
    (value, tenant) => checkedIdentityErasurePlan(value, tenant, receipt),
    expanded,
    JSON.stringify([
      "identity-erasure-preview",
      receipt.kind,
      receipt.identity_id,
      receipt.review_sha256,
    ]),
  );

  return (
    <details
      className="historical-policy"
      onToggle={(event) => setExpanded(event.currentTarget.open)}
    >
      <summary>Review identity removal preview</summary>
      {expanded && (
        <section aria-label="Identity removal preview">
          {plan.isFetching || plan.isPending ? (
            <Loading text="Checking the approved removal scope…" />
          ) : plan.isError ? (
            <ErrorPanel error={plan.error} retry={() => void plan.refetch()} />
          ) : (
            <>
              <p>Preview only. Removal requires a separate confirmation.</p>
              <Facts
                values={[
                  [
                    "Plan fingerprint",
                    <Reference key="plan" value={plan.data.plan_sha256} />,
                  ],
                ]}
              />
              {plan.data.kind === "device" ? (
                <>
                  <ul aria-label="Device fields planned for removal">
                    {plan.data.clear_fields.map((field) => (
                      <li key={field}>{deviceClearLabels[field]}</li>
                    ))}
                  </ul>
                  <p>
                    Device identifiers, archive clocks and historical references
                    are preserved.
                  </p>
                </>
              ) : (
                <p>
                  Source replay identity is preserved. No additional source
                  fields are listed for removal.
                </p>
              )}
            </>
          )}
          {deviceHeader && (
            <DeviceErasureControl
              header={deviceHeader}
              approval={receipt}
              plan={plan.isSuccess && !plan.isFetching ? plan.data : undefined}
              refresh={() => void plan.refetch()}
            />
          )}
        </section>
      )}
    </details>
  );
}
