"use client";

import { useState } from "react";
import { Layers01Icon } from "@hugeicons/core-free-icons";
import { BaselinePanel } from "./inventory-detail";
import { usePages, RecordPager } from "./investigation-common";
import { Icon, ErrorPanel, Loading, PageHeading, useResource } from "./ui";
import type { Outputs } from "../lib/api/client.ts";

type Device = Outputs["device_detail_api_v1_devices__device_id__get"];
export function Baselines() {
  const pages = usePages();
  const devices = useResource("devices_api_v1_devices_get", {
    query: { limit: 10, after: pages.after, include_archived: true },
  });
  const [device, setDevice] = useState<Device>();
  const [segment, setSegment] = useState("");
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
                value={device?.id ?? ""}
                onChange={(event) => {
                  setDevice(
                    devices.data.items.find(
                      (item) => item.id === event.target.value,
                    ),
                  );
                  setSegment("");
                }}
              >
                <option value="">Choose a device</option>
                {device &&
                  !devices.data.items.some((item) => item.id === device.id) && (
                    <option value={device.id}>
                      {device.asset_tag} · {device.name}
                      {device.archived_at ? " · archived" : ""}
                    </option>
                  )}
                {devices.data.items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.asset_tag} · {item.name}
                    {item.archived_at ? " · archived" : ""}
                  </option>
                ))}
              </select>
            </label>
            {!devices.data.items.length && <p>No inventory on this page.</p>}
            <RecordPager
              label="Baseline inventory"
              pages={pages}
              next={devices.data.next_cursor}
            />
          </>
        )}
      </section>
      {device && (
        <BaselinePanel
          key={device.id}
          deviceId={device.id}
          archived={device.archived_at !== null}
          segment={segment}
          setSegment={setSegment}
        />
      )}
    </>
  );
}
