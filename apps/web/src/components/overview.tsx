"use client";

import {
  AlertCircleIcon,
  ComputerIcon,
  Layers01Icon,
  Radar01Icon,
  Shield01Icon,
} from "@hugeicons/core-free-icons";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Time,
  useResource,
} from "./ui";
import {
  AlertTable,
  RefreshButton,
  type AlertRef,
} from "./investigation-common";

type Props = {
  openDevices: () => void;
  openSensors: () => void;
  openAlerts: () => void;
  openIncidents: () => void;
  openAlert: (target: AlertRef) => void;
};
export function Count({ value }: { value: string }) {
  return (
    <span className="exact-count">
      {value.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}
    </span>
  );
}

export function Overview({
  openDevices,
  openSensors,
  openAlerts,
  openIncidents,
  openAlert,
}: Props) {
  const summary = useResource(
    "monitoring_summary_api_v1_dashboard_summary_get",
    {},
  );
  const alerts = useResource("alerts_api_v1_alerts_get", {
    query: { limit: 5 },
  });
  const value = summary.data;
  const pending = summary.isPending || summary.isFetching;
  return (
    <>
      <PageHeading
        eyebrow="Monitoring workspace"
        title="Overview"
        actions={
          <RefreshButton
            busy={summary.isFetching || alerts.isFetching}
            refresh={() => {
              void summary.refetch();
              void alerts.refetch();
            }}
          />
        }
      >
        Review retained synthetic metadata, then follow the evidence into a
        human investigation.
      </PageHeading>
      <div className="visibility-note">
        <Icon icon={Shield01Icon} size={40} />
        <div>
          <strong>Synthetic lab · Capture coverage unverified</strong>
          <p>
            Sensor contact confirms received heartbeats. It does not establish
            complete traffic visibility or device condition.
          </p>
        </div>
      </div>
      {summary.isError ? (
        <ErrorPanel
          error={summary.error}
          retry={() => void summary.refetch()}
        />
      ) : pending || !value ? (
        <Loading text="Loading retained-record summary…" />
      ) : (
        <>
          <p className="overview-as-of">
            Retained records as of <Time value={value.as_of} />
          </p>
          <div className="overview-stats">
            <section className="overview-stat">
              <Icon icon={ComputerIcon} size={40} />
              <h2>Registered devices</h2>
              <strong className="metric-value">
                <Count value={value.inventory.registered} />
              </strong>
              <p>
                <Count value={value.inventory.active} /> active inventory ·{" "}
                <Count value={value.inventory.archived} /> archived
              </p>
              <button
                type="button"
                className="record-link"
                onClick={openDevices}
              >
                Review inventory
              </button>
            </section>
            <section className="overview-stat">
              <Icon icon={Radar01Icon} size={40} />
              <h2>Sensor contact</h2>
              <strong className="metric-value">
                <Count value={value.sensors.recent_contact} />
              </strong>
              <p>
                Recent · <Count value={value.sensors.stale_contact} /> stale ·{" "}
                <Count value={value.sensors.unknown_contact} /> unknown
              </p>
              <button
                type="button"
                className="record-link"
                onClick={openSensors}
              >
                Review sensor visibility
              </button>
            </section>
            <section className="overview-stat">
              <Icon icon={AlertCircleIcon} size={40} />
              <h2>Retained alerts</h2>
              <strong className="metric-value">
                <Count value={value.alerts.total} />
              </strong>
              <p>
                <Count value={value.alerts.network} /> network ·{" "}
                <Count value={value.alerts.sensor} /> sensor visibility
              </p>
              <button
                type="button"
                className="record-link"
                onClick={openAlerts}
              >
                Review investigative signals
              </button>
            </section>
            <section className="overview-stat">
              <Icon icon={Layers01Icon} size={40} />
              <h2>Human investigations</h2>
              <strong className="metric-value">
                <Count value={value.incidents.total} />
              </strong>
              <p>
                <Count value={value.incidents.open} /> open ·{" "}
                <Count value={value.incidents.under_review} /> under review
              </p>
              <button
                type="button"
                className="record-link"
                onClick={openIncidents}
              >
                Review investigations
              </button>
            </section>
          </div>
        </>
      )}
      <div className="overview-grid">
        <section className="panel">
          <header className="panel-heading">
            <div>
              <h2>Recently recorded alerts</h2>
              <p>Severity, evidence and identity confidence remain separate.</p>
            </div>
            <button
              type="button"
              className="button secondary"
              onClick={openAlerts}
            >
              All alerts
            </button>
          </header>
          {alerts.isError ? (
            <ErrorPanel
              error={alerts.error}
              retry={() => void alerts.refetch()}
            />
          ) : alerts.isPending || alerts.isFetching ? (
            <Loading text="Loading recent alerts…" />
          ) : alerts.data.items.length ? (
            <AlertTable items={alerts.data.items} choose={openAlert} />
          ) : (
            <div className="state-panel">
              No retained alerts. This does not establish complete capture
              visibility.
            </div>
          )}
        </section>
        {!summary.isError && !pending && value && (
          <aside
            className="panel overview-context"
            aria-label="Metadata scope and time"
          >
            <h2>Metadata scope</h2>
            <dl className="record-facts">
              <div>
                <dt>Retained events</dt>
                <dd>
                  <Count value={value.events.retained} />
                </dd>
              </div>
              <div>
                <dt>Resolved original identity</dt>
                <dd>
                  <Count value={value.events.resolved_identity} />
                </dd>
              </div>
              <div>
                <dt>Unknown original identity</dt>
                <dd>
                  <Count value={value.events.unknown_identity} />
                </dd>
              </div>
              <div>
                <dt>Ambiguous original identity</dt>
                <dd>
                  <Count value={value.events.ambiguous_identity} />
                </dd>
              </div>
              <div>
                <dt>Clock skew suspected</dt>
                <dd>
                  <Count value={value.events.skew_suspected} />
                </dd>
              </div>
              <div>
                <dt>Latest source observed time</dt>
                <dd>
                  <Time value={value.events.latest_observed_at} />
                </dd>
              </div>
              <div>
                <dt>Latest event receive time</dt>
                <dd>
                  <Time value={value.events.latest_received_at} />
                </dd>
              </div>
              <div>
                <dt>Latest heartbeat receive time</dt>
                <dd>
                  <Time value={value.sensors.latest_received_at} />
                </dd>
              </div>
            </dl>
            <p className="muted">
              Original identity is an observation-time mapping, not proof of
              physical device identity. Absence of records may reflect a
              visibility gap.
            </p>
          </aside>
        )}
      </div>
    </>
  );
}
