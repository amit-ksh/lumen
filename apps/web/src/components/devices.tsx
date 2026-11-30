"use client";

import { useState } from "react";
import { EmptyState } from "./ui";
import {
  ComputerIcon,
  PlusSignIcon,
  RefreshIcon,
  Search01Icon,
  PencilEdit01Icon,
  Archive01Icon,
  ArrowLeft01Icon,
} from "@hugeicons/core-free-icons";
import type { Inputs } from "../lib/api/client.ts";
import { DevicePeers } from "./device-peers";
import { archivedDeviceHeader } from "./device-erasure-intent";
import {
  DeviceErasureResult,
  useDeviceErasureEvidence,
} from "./device-erasure-workflow";
import { AlertTable, Reference, type AlertRef } from "./investigation-common";
import { useSession } from "./session-provider";
import { DeviceEditor } from "./device-editor";
import { StatStrip, tally } from "./stat-strip";
import { IdentityRetentionReview } from "./identity-retention-review";
import { BaselinePanel, MappingPanel } from "./inventory-detail";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Pagination,
  profileLabels,
  Time,
  useDevicePage,
  useDeviceRead,
  useResource,
} from "./ui";

type DeviceActions = {
  openEvents?: (
    filters: NonNullable<Inputs["events_api_v1_events_get"]["query"]>,
  ) => void;
  openAlert?: (target: AlertRef) => void;
  openAlerts?: (deviceId: string) => void;
};
export function Devices({
  initialId,
  ...actions
}: DeviceActions & { initialId?: string } = {}) {
  const { state } = useSession();
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [archived, setArchived] = useState(false);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<string | undefined>(initialId);
  const [creating, setCreating] = useState(false);
  const query = useDevicePage({
    limit: 20,
    after: cursors.at(-1),
    include_archived: archived,
  });
  if (selected)
    return (
      <DeviceDetail
        id={selected}
        back={() => setSelected(undefined)}
        {...actions}
      />
    );
  const rows =
    query.data?.items.filter((item) => {
      const searchable =
        "state" in item
          ? `Retained device ${item.id}`
          : `${item.name} ${item.asset_tag} ${profileLabels[item.profile]}`;
      return searchable.toLowerCase().includes(filter.toLowerCase());
    }) ?? [];
  return (
    <>
      <PageHeading
        eyebrow="Asset inventory"
        title="Devices"
        actions={
          <>
            <button
              className="button secondary"
              onClick={() => void query.refetch()}
              disabled={query.isFetching}
            >
              <Icon icon={RefreshIcon} size={19} />
              Refresh
            </button>
            {state.user?.role === "admin" && (
              <button className="button" onClick={() => setCreating(true)}>
                <Icon icon={PlusSignIcon} size={20} />
                Register device
              </button>
            )}
          </>
        }
      >
        Registered lab assets and their approved configuration.
      </PageHeading>
      <div className="visibility-note">
        <Icon icon={ComputerIcon} size={36} />
        <div>
          <strong>Inventory is ready for review</strong>
          <p>
            Review recorded observations and investigative signals in a device
            detail. Capture coverage and device availability remain unverified.
          </p>
        </div>
      </div>
      {query.data && (
        <StatStrip
          label="Devices on this page at a glance"
          stats={[
            {
              label: "Devices loaded",
              value: query.data.items.length,
              note: "this page only",
              hero: true,
            },
            {
              label: "Registered devices",
              value: tally(query.data.items, (d) => !d.archived_at),
              note: "this page",
            },
            {
              label: "Archived devices",
              value: tally(query.data.items, (d) => !!d.archived_at),
              note: archived ? "this page" : "not requested",
            },
            {
              label: "Matching the page filter",
              value: rows.length,
              note: filter ? "filter applied" : "no filter",
            },
          ]}
        />
      )}
      <section className="panel" aria-labelledby="inventory-title">
        <div className="panel-heading">
          <div>
            <h2 id="inventory-title">Registered devices</h2>
            <p>
              {query.data
                ? `${query.data.items.length} records on this page${query.data.next_cursor ? "; more pages available" : ""}`
                : "A verified inventory page will appear here."}
            </p>
          </div>
          <span className="pill">Synthetic lab</span>
        </div>
        <div className="toolbar">
          <label className="search-field">
            <Icon icon={Search01Icon} size={19} />
            <span className="sr-only">Filter this device page</span>
            <input
              type="search"
              placeholder="Filter by name, tag, profile or device reference"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
          </label>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={archived}
              onChange={(event) => {
                setArchived(event.target.checked);
                setCursors([undefined]);
              }}
            />
            Include archived
          </label>
        </div>
        {query.isPending || query.isFetching ? (
          <Loading />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
        ) : (
          <>
            {!rows.length ? (
              <EmptyState
                icon={ComputerIcon}
                title={
                  filter
                    ? "No records on this page match your filter."
                    : "No registered devices in this view."
                }
                action={
                  filter
                    ? { label: "Clear filter", run: () => setFilter("") }
                    : state.user?.role === "admin"
                      ? {
                          label: "Register device",
                          run: () => setCreating(true),
                        }
                      : { label: "Refresh", run: () => void query.refetch() }
                }
              >
                An empty list is a statement about this view, not about the
                network. Devices appear here once an administrator registers
                them.
              </EmptyState>
            ) : (
              <div
                className="table-scroll"
                role="region"
                aria-label="Registered device table"
                tabIndex={0}
              >
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Device</th>
                      <th scope="col">Profile</th>
                      <th scope="col">Inventory state</th>
                      <th scope="col">Last inventory update</th>
                      <th scope="col">
                        <span className="sr-only">Open</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((device) => (
                      <tr key={device.id}>
                        <td>
                          <button
                            className="record-link"
                            onClick={() => setSelected(device.id)}
                          >
                            <span className="device-symbol">
                              <Icon icon={ComputerIcon} size={25} />
                            </span>
                            <span>
                              {"state" in device ? (
                                <>
                                  <strong>Retained device identity</strong>
                                  <small>
                                    <Reference value={device.id} />
                                  </small>
                                </>
                              ) : (
                                <>
                                  <strong>{device.name}</strong>
                                  <small>{device.asset_tag}</small>
                                </>
                              )}
                            </span>
                          </button>
                        </td>
                        <td>
                          {"state" in device
                            ? "Cleared"
                            : profileLabels[device.profile]}
                        </td>
                        <td>
                          <span
                            className={`pill ${device.archived_at ? "neutral" : "soft"}`}
                          >
                            {"state" in device
                              ? "Content cleared"
                              : device.archived_at
                                ? "Archived"
                                : "Registered"}
                          </span>
                        </td>
                        <td>
                          <Time value={device.updated_at} />
                        </td>
                        <td>
                          <button
                            className="text-button"
                            onClick={() => setSelected(device.id)}
                            aria-label={`Review ${"state" in device ? "retained device " + device.id : device.asset_tag}`}
                          >
                            Review →
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pagination
              hasNext={!!query.data?.next_cursor}
              hasPrevious={cursors.length > 1}
              next={() => {
                setCursors([...cursors, query.data!.next_cursor!]);
                setFilter("");
              }}
              previous={() => {
                setCursors(cursors.slice(0, -1));
                setFilter("");
              }}
            />
          </>
        )}
      </section>
      {creating && <DeviceEditor close={() => setCreating(false)} />}
    </>
  );
}

function DeviceDetail({
  id,
  back,
  openEvents,
  openAlert,
  openAlerts,
}: { id: string; back: () => void } & DeviceActions) {
  const { session, state } = useSession();
  const query = useDeviceRead(id);
  const [editor, setEditor] = useState<"edit" | "archive">();
  const [segment, setSegment] = useState("");
  const removal = useDeviceErasureEvidence(id, query.data, query.refetch);
  const observed =
    query.isSuccess && !query.isFetching ? query.data : undefined;
  const device =
    removal.verified?.header ??
    (removal.reconciling && observed && !("state" in observed)
      ? undefined
      : observed);
  const content = device && !("state" in device) ? device : undefined;
  const editable =
    state.user?.role === "admin" && content?.archived_at === null
      ? content
      : undefined;
  return (
    <>
      <button className="text-button back-link" onClick={back}>
        <Icon icon={ArrowLeft01Icon} size={18} />
        Back to devices
      </button>
      <PageHeading
        eyebrow="Inventory record"
        title={
          content?.name ??
          (device ? "Retained device identity" : "Device review")
        }
        actions={
          <button
            className="button secondary"
            onClick={() => void session.queries.invalidateQueries()}
            disabled={query.isFetching}
          >
            <Icon icon={RefreshIcon} size={18} />
            Refresh record
          </button>
        }
      >
        {content?.asset_tag ??
          (device ? (
            <Reference value={device.id} />
          ) : (
            "Approved inventory and configuration history"
          ))}
      </PageHeading>
      <DeviceErasureResult evidence={removal} />
      {removal.reconciling && !device ? null : !device &&
        (query.isPending || query.isFetching) ? (
        <Loading />
      ) : !device ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <section
            className="panel record-summary"
            aria-label="Device inventory details"
          >
            <div className="summary-symbol">
              <Icon icon={ComputerIcon} size={42} />
            </div>
            <div>
              <h2>
                {content
                  ? profileLabels[content.profile]
                  : "Cleared inventory content"}
              </h2>
              <p>
                {content
                  ? content.description ||
                    "No additional inventory description."
                  : "The device reference, archive time and related history remain available."}
              </p>
              <div className="inline-facts">
                <span className="pill neutral">
                  {content
                    ? device.archived_at
                      ? "Archived inventory"
                      : "Registered inventory"
                    : "Content cleared"}
                </span>
                <span>Record version {device.version}</span>
                <span>Availability unverified</span>
              </div>
              {device.archived_at && (
                <p>
                  Archived <Time value={device.archived_at} />
                  {content?.archive_reason && <> · {content.archive_reason}</>}
                </p>
              )}
            </div>
            {editable && (
              <div className="record-actions">
                <button
                  className="button secondary"
                  onClick={() => setEditor("edit")}
                >
                  <Icon icon={PencilEdit01Icon} size={18} />
                  Edit inventory
                </button>
                <button
                  className="button quiet"
                  onClick={() => setEditor("archive")}
                >
                  <Icon icon={Archive01Icon} size={18} />
                  Archive record
                </button>
              </div>
            )}
          </section>
          <IdentityRetentionReview
            key={id}
            kind="device"
            identityId={id}
            deviceHeader={archivedDeviceHeader(content)}
          />
          <div className="detail-grid">
            <MappingPanel
              deviceId={id}
              selectSegment={setSegment}
              archived={device.archived_at !== null}
            />
            <BaselinePanel
              deviceId={id}
              segment={segment}
              setSegment={setSegment}
              archived={device.archived_at !== null}
            />
          </div>
          <DevicePeers deviceId={id} openEvents={openEvents} />
          {openAlert && (
            <DeviceAlerts
              deviceId={id}
              openAlert={openAlert}
              openAlerts={openAlerts}
            />
          )}
          {editor && editable && (
            <DeviceEditor
              device={editable}
              archive={editor === "archive"}
              close={() => setEditor(undefined)}
            />
          )}
        </>
      )}
    </>
  );
}

function DeviceAlerts({
  deviceId,
  openAlert,
  openAlerts,
}: {
  deviceId: string;
  openAlert: (target: AlertRef) => void;
  openAlerts?: (deviceId: string) => void;
}) {
  const query = useResource("alerts_api_v1_alerts_get", {
    query: { kind: "network", device_id: deviceId, limit: 5 },
  });
  return (
    <section className="panel" aria-label="Device investigative signals">
      <header className="panel-heading">
        <div>
          <h2>Device investigative signals</h2>
          <p>
            Recently recorded network alerts with this original device
            attribution.
          </p>
        </div>
        {openAlerts && (
          <button
            type="button"
            className="button secondary"
            onClick={() => openAlerts(deviceId)}
          >
            All device alerts
          </button>
        )}
      </header>
      {query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : query.isPending || query.isFetching ? (
        <Loading />
      ) : query.data.items.length ? (
        <AlertTable items={query.data.items} choose={openAlert} />
      ) : (
        <div className="state-panel">
          No retained network alerts for this original attribution. This does
          not establish complete visibility.
        </div>
      )}
    </section>
  );
}
