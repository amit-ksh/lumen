"use client";

import { useState, type ComponentType, type FormEvent } from "react";
import { EmptyState } from "./ui";
import { AlertCircleIcon, Briefcase01Icon } from "@hugeicons/core-free-icons";
import { PlusSignIcon } from "@hugeicons/core-free-icons";
import type { Inputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { SavedFilters } from "./saved-filters";
import { StatStrip, tally } from "./stat-strip";
import { CsvSelection } from "./csv-selection";
import { ErrorPanel, Icon, Loading, PageHeading, useResource } from "./ui";
import { AlertRecord } from "./alert-record";
import { InvestigationRetirement } from "./investigation-retirement";
import { IncidentRecord } from "./incident-record";
import { EventRecord } from "./events";
import { WorkflowDialog } from "./workflow-action";
import {
  AlertTable,
  InvestigationCaveat,
  kindLabels,
  RecordPager,
  RefreshButton,
  Severity,
  SourcePeriod,
  Status,
  usePages,
  type AlertRef,
  type IncidentRef,
  type Receipt,
} from "./investigation-common";

type Filters = Omit<
  NonNullable<Inputs["incidents_api_v1_incidents_get"]["query"]>,
  "after" | "limit"
>;
type Selection =
  | { resource: "alert"; target: AlertRef }
  | { resource: "incident"; target: IncidentRef }
  | { resource: "event"; id: string };
type Props = {
  mode: "alerts" | "incidents";
  initialSelection?: Selection;
  initialFilters?: Filters;
  RelatedCases: ComponentType<{
    target: AlertRef;
    openCase: (target: IncidentRef) => void;
  }>;
};
const uuidPattern =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

export function Investigations(props: Props) {
  return (
    <InvestigationList
      key={
        props.mode +
        ":" +
        JSON.stringify([props.initialSelection, props.initialFilters])
      }
      {...props}
    />
  );
}

function InvestigationList({
  mode,
  RelatedCases,
  initialSelection,
  initialFilters,
}: Props) {
  const { session, state } = useSession();
  const pages = usePages();
  const [filters, setFilters] = useState<Filters>(initialFilters ?? {});
  const [filterForm, setFilterForm] = useState(0);
  const [trail, setTrail] = useState<Selection[]>(
    initialSelection ? [initialSelection] : [],
  );
  const [creating, setCreating] = useState(false);
  const [retirement, setRetirement] = useState<{
    target: IncidentRef;
    title?: string;
  }>();
  const selected = trail.at(-1);
  const { status: humanStatus, ...common } = filters;
  const alerts = useResource(
    "alerts_api_v1_alerts_get",
    {
      query: {
        ...common,
        kind: common.kind === "manual" ? undefined : common.kind,
        limit: 20,
        after: pages.after,
      },
    },
    mode === "alerts" && !selected,
  );
  const incidents = useResource(
    "incidents_api_v1_incidents_get",
    {
      query: { ...common, status: humanStatus, limit: 20, after: pages.after },
    },
    mode === "incidents" && !selected,
  );
  const mayWrite =
    state.user?.role === "admin" || state.user?.role === "analyst";
  function back() {
    setTrail((current) => current.slice(0, -1));
  }
  function openAlert(target: AlertRef) {
    setTrail((current) => [...current, { resource: "alert", target }]);
  }
  function openCase(target: IncidentRef) {
    setTrail((current) => [...current, { resource: "incident", target }]);
  }
  function openEvent(id: string) {
    if (mayWrite)
      setTrail((current) => [...current, { resource: "event", id }]);
  }
  function created(receipt: Receipt) {
    setCreating(false);
    setTrail([
      {
        resource: "incident",
        target: { kind: receipt.kind, id: receipt.incident_id },
      },
    ]);
    void session.queries.invalidateQueries({ refetchType: "none" });
  }
  function reconcileCreation() {
    setCreating(false);
    pages.reset();
    setFilters({ kind: "manual" });
    setFilterForm((value) => value + 1);
    void session.queries.invalidateQueries();
  }
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next: Filters = {};
    const kind = String(data.get("kind") ?? "");
    const rule = String(data.get("rule_id") ?? "");
    const severity = String(data.get("severity") ?? "");
    const status = String(data.get("status") ?? "");
    if (kind) next.kind = kind as Filters["kind"];
    if (rule) next.rule_id = rule as Filters["rule_id"];
    if (severity) next.severity = severity as Filters["severity"];
    if (mode === "incidents" && status)
      next.status = status as Filters["status"];
    for (const field of [
      "device_id",
      "sensor_id",
      "created_from",
      "created_until",
    ] as const) {
      const value = String(data.get(field) ?? "").trim();
      if (value) next[field] = value;
    }
    pages.reset();
    setFilters(next);
    setFilterForm((value) => value + 1);
  }
  if (retirement && state.user?.role === "admin")
    return (
      <InvestigationRetirement
        target={retirement.target}
        title={retirement.title}
        dispatched={() => setRetirement({ target: retirement.target })}
        back={() => {
          setRetirement(undefined);
          setTrail([]);
        }}
      />
    );
  if (selected?.resource === "incident")
    return (
      <IncidentRecord
        key={"incident:" + selected.target.kind + ":" + selected.target.id}
        target={selected.target}
        reviewRetirement={(title) =>
          setRetirement({ target: selected.target, title })
        }
        back={back}
        openAlert={openAlert}
      />
    );
  if (selected?.resource === "alert")
    return (
      <AlertRecord
        key={"alert:" + selected.target.kind + ":" + selected.target.id}
        target={selected.target}
        back={back}
        openEvent={openEvent}
        relatedCases={
          <RelatedCases target={selected.target} openCase={openCase} />
        }
      />
    );
  if (selected?.resource === "event")
    return (
      <EventRecord key={"event:" + selected.id} id={selected.id} back={back} />
    );
  const query = mode === "alerts" ? alerts : incidents;
  return (
    <>
      <PageHeading
        eyebrow="Human investigation workspace"
        title={mode === "alerts" ? "Alerts" : "Incidents"}
        actions={
          <>
            <RefreshButton
              busy={query.isFetching}
              refresh={() => void query.refetch()}
            />
            {mode === "incidents" && mayWrite && (
              <button
                type="button"
                className="button"
                onClick={() => setCreating(true)}
              >
                <Icon icon={PlusSignIcon} size={20} />
                Create manual investigation
              </button>
            )}
          </>
        }
      >
        {mode === "alerts"
          ? "Deterministic investigative signals with original evidence."
          : "Human investigation state, original membership and immutable activity."}
      </PageHeading>
      <InvestigationCaveat />
      {mode === "alerts" && alerts.data && (
        <StatStrip
          label="Alerts on this page at a glance"
          stats={[
            {
              label: "Alerts loaded",
              value: alerts.data.items.length,
              note: "this page only",
              hero: true,
            },
            {
              label: "Medium-severity alerts",
              value: tally(alerts.data.items, (a) => a.severity === "medium"),
              note: "this page",
            },
            {
              label: "Low-severity alerts",
              value: tally(alerts.data.items, (a) => a.severity === "low"),
              note: "this page",
            },
            {
              label: "Alerts without a severity",
              value: tally(alerts.data.items, (a) => a.severity === null),
              note: "this page",
            },
          ]}
        />
      )}
      {mode === "incidents" && incidents.data && (
        <StatStrip
          label="Investigations on this page at a glance"
          stats={[
            {
              label: "Investigations loaded",
              value: incidents.data.items.length,
              note: "this page only",
              hero: true,
            },
            {
              label: "Open investigations",
              value: tally(incidents.data.items, (i) => i.status === "open"),
              note: "this page",
            },
            {
              label: "Investigations under review",
              value: tally(
                incidents.data.items,
                (i) => i.status === "under_review",
              ),
              note: "this page",
            },
            {
              label: "Resolved investigations",
              value: tally(
                incidents.data.items,
                (i) => i.status === "resolved",
              ),
              note: "this page",
            },
          ]}
        />
      )}
      <div className="filter-toolbar">
        <section className="panel" aria-labelledby="investigation-filter-title">
          <h2 id="investigation-filter-title">Filter {mode}</h2>
          <form key={filterForm} onSubmit={apply}>
            <div className="filter-grid">
              <label>
                Record type
                <select name="kind" defaultValue={filters.kind ?? ""}>
                  <option value="">All types</option>
                  <option value="network">Network</option>
                  <option value="sensor">Sensor visibility</option>
                  <option value="signal">Signal (DNS)</option>
                  {mode === "incidents" && (
                    <option value="manual">Manual</option>
                  )}
                </select>
              </label>
              <label>
                Rule
                <select name="rule_id" defaultValue={filters.rule_id ?? ""}>
                  <option value="">All rules</option>
                  {[
                    "NET-001",
                    "NET-002",
                    "NET-003",
                    "NET-004",
                    "SYS-001",
                    "DNS-001",
                    "ID-001",
                    "ID-002",
                  ].map((rule) => (
                    <option key={rule} value={rule}>
                      {rule}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Severity
                <select name="severity" defaultValue={filters.severity ?? ""}>
                  <option value="">All severities, including unknown</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                </select>
              </label>
              {mode === "incidents" && (
                <label>
                  Human status
                  <select name="status" defaultValue={filters.status ?? ""}>
                    <option value="">All human statuses</option>
                    <option value="open">Open</option>
                    <option value="under_review">Under review</option>
                    <option value="resolved">Resolved</option>
                  </select>
                </label>
              )}
            </div>
            <details>
              <summary>Creation-time and reference filters</summary>
              <div className="filter-grid">
                <label>
                  Device reference
                  <input
                    name="device_id"
                    defaultValue={filters.device_id ?? ""}
                    pattern={uuidPattern}
                    maxLength={36}
                    spellCheck={false}
                  />
                </label>
                <label>
                  Sensor reference
                  <input
                    name="sensor_id"
                    defaultValue={filters.sensor_id ?? ""}
                    pattern={uuidPattern}
                    maxLength={36}
                    spellCheck={false}
                  />
                </label>
                <label>
                  Created from (inclusive)
                  <input
                    name="created_from"
                    defaultValue={filters.created_from ?? ""}
                    placeholder="2026-11-06T00:00:00Z"
                    minLength={20}
                    maxLength={32}
                    spellCheck={false}
                  />
                </label>
                <label>
                  Created until (exclusive)
                  <input
                    name="created_until"
                    defaultValue={filters.created_until ?? ""}
                    placeholder="2026-11-07T00:00:00Z"
                    minLength={20}
                    maxLength={32}
                    spellCheck={false}
                  />
                </label>
              </div>
              <p className="small">
                Use ISO timestamps with UTC or an explicit offset. Creation
                filters use server record time; original event/contact clocks
                remain separate.
              </p>
            </details>
            <div className="form-actions">
              <button type="submit" className="button">
                Apply {mode} filters
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  pages.reset();
                  setFilters({});
                  setFilterForm((value) => value + 1);
                }}
              >
                Clear {mode} filters
              </button>
            </div>
          </form>
        </section>
        <SavedFilters
          resource={mode}
          filters={
            mode === "alerts"
              ? {
                  ...common,
                  kind: common.kind === "manual" ? undefined : common.kind,
                }
              : filters
          }
          apply={(selection) => {
            if (selection.resource === "events") return;
            pages.reset();
            setFilters({ ...selection.filters });
            setFilterForm((value) => value + 1);
          }}
        />
      </div>
      <section className="panel" aria-labelledby="investigation-records-title">
        <h2 id="investigation-records-title">
          {mode === "alerts"
            ? "Investigative alert records"
            : "Investigation records"}
        </h2>
        {query.isPending || query.isFetching ? (
          <Loading text="Loading the authorized records page…" />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
        ) : (
          <>
            <p>
              {query.data.items.length}
              {query.data.items.length === 1 ? " record" : " records"} on this
              page
              {query.data.next_cursor ? "; more pages available" : ""}. Live
              pages can change as records arrive; refresh from the first page
              for new records.
            </p>
            {mode === "alerts" && alerts.data && (
              <>
                {alerts.data.items.length ? (
                  <AlertTable items={alerts.data.items} choose={openAlert} />
                ) : (
                  <EmptyState
                    icon={AlertCircleIcon}
                    title="No alerts retained in this view."
                    action={{
                      label: "Clear alert filters",
                      run: () => {
                        pages.reset();
                        setFilters({});
                        setFilterForm((value) => value + 1);
                      },
                    }}
                  >
                    No alerts match this view. Silence is a telemetry question,
                    not a clean bill of health: it does not establish absence of
                    activity or complete capture visibility.
                  </EmptyState>
                )}
              </>
            )}
            {mode === "incidents" && incidents.data && (
              <>
                {incidents.data.items.length ? (
                  <CsvSelection
                    key={incidents.dataUpdatedAt}
                    resource="incidents"
                    records={incidents.data.items.map(({ kind, id }) => ({
                      kind,
                      id,
                    }))}
                  >
                    {(csv) => (
                      <div
                        className="table-scroll"
                        role="region"
                        aria-label="Human investigation records"
                        tabIndex={0}
                      >
                        <table>
                          <thead>
                            <tr>
                              {csv && <th scope="col">Select</th>}
                              <th scope="col">Investigation</th>
                              <th scope="col">Human status</th>
                              <th scope="col">Derived severity</th>
                              <th scope="col">Original time basis</th>
                              <th scope="col">Action</th>
                            </tr>
                          </thead>
                          <tbody>
                            {incidents.data.items.map((item) => (
                              <tr key={item.kind + ":" + item.id}>
                                {csv && (
                                  <td>
                                    <label className="checkbox-label csv-row-choice">
                                      <input
                                        type="checkbox"
                                        aria-label={
                                          "Select investigation " +
                                          item.title +
                                          " (" +
                                          item.kind +
                                          ")"
                                        }
                                        checked={csv.checked(item)}
                                        disabled={csv.busy}
                                        onChange={() => csv.toggle(item)}
                                      />
                                    </label>
                                  </td>
                                )}
                                <td>
                                  <strong>{item.title}</strong>
                                  <span className="cell-subtitle">
                                    {kindLabels[item.kind]} · {item.alert_count}{" "}
                                    recorded linked alerts
                                  </span>
                                </td>
                                <td>
                                  <Status value={item.status} />
                                </td>
                                <td>
                                  <Severity value={item.severity_max} />
                                </td>
                                <td>
                                  <SourcePeriod record={item} />
                                </td>
                                <td>
                                  <button
                                    type="button"
                                    className="button secondary"
                                    onClick={() =>
                                      openCase({ kind: item.kind, id: item.id })
                                    }
                                    aria-label={
                                      "Review investigation: " + item.title
                                    }
                                  >
                                    Review investigation
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CsvSelection>
                ) : (
                  <EmptyState
                    icon={Briefcase01Icon}
                    title="No investigations match this view."
                    action={{
                      label: "Clear incident filters",
                      run: () => {
                        pages.reset();
                        setFilters({});
                        setFilterForm((value) => value + 1);
                      },
                    }}
                  >
                    Investigations are opened by people from an alert or by
                    hand. None being open says nothing about the network.
                  </EmptyState>
                )}
              </>
            )}
            <RecordPager
              label={mode === "alerts" ? "Alerts" : "Investigations"}
              pages={pages}
              next={query.data.next_cursor}
            />
          </>
        )}
      </section>
      {creating && (
        <WorkflowDialog
          action={{ type: "create" }}
          saved={created}
          close={() => setCreating(false)}
          review={reconcileCreation}
        />
      )}
    </>
  );
}
