"use client";

import { useState } from "react";
import {
  DocumentValidationIcon,
  Layers01Icon,
} from "@hugeicons/core-free-icons";
import { EmptyState } from "./ui";
import { BaselinePanel } from "./inventory-detail";
import { usePages, RecordPager } from "./investigation-common";
import {
  Icon,
  ErrorPanel,
  Loading,
  PageHeading,
  useDevicePage,
  useDeviceRead,
} from "./ui";
import { deviceOptionLabel } from "./device-read";

export function Baselines() {
  const pages = usePages();
  const devices = useDevicePage({
    limit: 10,
    after: pages.after,
    include_archived: true,
  });
  const [deviceId, setDeviceId] = useState("");
  const device = useDeviceRead(deviceId);
  const [segment, setSegment] = useState("");
  const listed = devices.data?.items.find((item) => item.id === deviceId);
  return (
    <>
      <PageHeading eyebrow="Approved configuration" title="Baselines">
        Review immutable device/segment approvals. Current administrators can
        publish complete, reasoned snapshots.
      </PageHeading>
      <div className="visibility-note">
        <Icon icon={Layers01Icon} size={40} />
        <div>
          <strong>Configuration and observations remain separate</strong>
          <p>
            Approved policy does not establish device identity, capture coverage
            or clinical condition. Changes preserve original alert evidence.
          </p>
        </div>
      </div>
      <section className="panel">
        <h2>Choose inventory scope</h2>
        {devices.isPending || devices.isFetching ? (
          <Loading />
        ) : devices.isError ? (
          <ErrorPanel
            error={devices.error}
            retry={() => void devices.refetch()}
          />
        ) : (
          <>
            <label>
              Device for baseline review
              <select
                value={deviceId}
                onChange={(event) => {
                  setDeviceId(event.target.value);
                  setSegment("");
                }}
              >
                <option value="">Choose a device</option>
                {deviceId &&
                  !devices.data.items.some((item) => item.id === deviceId) && (
                    <option value={deviceId}>
                      Selected device · {deviceId}
                    </option>
                  )}
                {devices.data.items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {deviceId === item.id && !("state" in item)
                      ? device.isSuccess && !device.isFetching
                        ? deviceOptionLabel(device.data)
                        : `Selected device · ${item.id}`
                      : deviceOptionLabel(item)}
                  </option>
                ))}
              </select>
            </label>
            {!devices.data.items.length && (
              <EmptyState
                icon={DocumentValidationIcon}
                title="No inventory on this page."
                action={{ label: "Refresh", run: () => void devices.refetch() }}
              >
                Baselines belong to registered devices. Register a device in
                Devices first; without a baseline nothing can be compared.
              </EmptyState>
            )}
            <RecordPager
              label="Baseline inventory"
              pages={pages}
              next={devices.data.next_cursor}
            />
          </>
        )}
      </section>
      {deviceId &&
        (device.isPending || device.isFetching ? (
          <Loading text="Checking the selected inventory scope…" />
        ) : device.isError ? (
          <ErrorPanel
            error={device.error}
            retry={() => void device.refetch()}
          />
        ) : (
          <BaselinePanel
            key={deviceId}
            deviceId={deviceId}
            archived={
              device.data.archived_at !== null ||
              (listed != null && listed.archived_at !== null)
            }
            segment={segment}
            setSegment={setSegment}
          />
        ))}
    </>
  );
}
