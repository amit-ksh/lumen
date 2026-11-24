"use client";

import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time, useResource } from "./ui";

const labels = {
  model: "Model (CMMS)",
  location_label: "Location label (CMMS)",
  nac_posture: "Posture label (NAC)",
  lldp_neighbor: "LLDP neighbor",
} as const;

/**
 * Imported descriptive attributes for one device. Local lab only; external gate open. Values come
 * from uploaded synthetic files and are rendered as text; they never alter identity resolution.
 */
export function ExternalAttributesPanel({ deviceId }: { deviceId: string }) {
  const { state } = useSession();
  const role = state.user?.role;
  const mayRead = role === "admin" || role === "analyst";
  const query = useResource(
    "device_external_attributes_api_v1_devices__device_id__external_attributes_get",
    { path: { device_id: deviceId } },
    mayRead,
    "external-attributes",
  );
  if (!mayRead) return null;
  return (
    <section className="panel" aria-labelledby="external-attributes-title">
      <div className="panel-heading">
        <h2 id="external-attributes-title">Imported attributes</h2>
      </div>
      <p>
        Local lab only; external gate open. Descriptive context from synthetic
        CMMS, NAC and LLDP files, with source and confidence. It does not change
        which device an address belongs to.
      </p>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading imported attributes…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : !query.data.items.length ? (
        <p>No imported attribute is recorded for this device.</p>
      ) : (
        <ul className="policy-list">
          {query.data.items.map((item) => (
            <li key={item.id}>
              <span>
                {labels[item.attribute]}
                {item.qualifier && (
                  <>
                    {" "}
                    (<bdi>{item.qualifier}</bdi>)
                  </>
                )}
                : <bdi className="mono">{item.value}</bdi>
              </span>
              <span className="small">
                Source {item.source_kind.toUpperCase()} · {item.confidence}{" "}
                confidence
              </span>
              <span className="small">
                From <Time value={item.effective_from} />
                {item.effective_until ? (
                  <>
                    {" "}
                    until <Time value={item.effective_until} />
                  </>
                ) : (
                  " · current"
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
