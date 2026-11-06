"use client";

import { ErrorPanel, Loading, Time, useResource } from "./ui";
import {
  kindLabels,
  RecordPager,
  Severity,
  Status,
  usePages,
  type AlertRef,
  type IncidentRef,
} from "./investigation-common";

type Props = { target: AlertRef; openCase: (target: IncidentRef) => void };

export function RelatedCases(props: Props) {
  return (
    <RelatedCaseList
      key={props.target.kind + ":" + props.target.id}
      {...props}
    />
  );
}

function RelatedCaseList({ target, openCase }: Props) {
  const pages = usePages();
  const resource = useResource(
    "alert_incidents_api_v1_alerts__alert_id__incidents_get",
    {
      path: { alert_id: target.id },
      query: { kind: target.kind, limit: 10, after: pages.after },
    },
  );
  return (
    <section
      className="panel related-cases"
      aria-label="Related investigations"
    >
      <header className="panel-heading">
        <div>
          <h2>Related investigations</h2>
          <p>Original automatic grouping and explicit human links.</p>
        </div>
      </header>
      {resource.isError ? (
        <ErrorPanel
          error={resource.error}
          retry={() => void resource.refetch()}
        />
      ) : resource.isPending || resource.isFetching ? (
        <Loading text="Loading actual case links…" />
      ) : (
        <>
          {resource.data.items.length ? (
            <ul className="linked-case-list">
              {resource.data.items.map((item) => (
                <li key={item.kind + ":" + item.id}>
                  <button
                    className="record-link"
                    type="button"
                    onClick={() => openCase({ kind: item.kind, id: item.id })}
                  >
                    {item.title}
                  </button>
                  <div className="record-tags">
                    <span>{kindLabels[item.kind]}</span>
                    <Status value={item.status} />
                    <Severity value={item.severity_max} />
                  </div>
                  <p className="muted">
                    Recorded <Time value={item.created_at} />
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <div className="state-panel">
              No linked investigations in this page.
            </div>
          )}
        </>
      )}
      <RecordPager
        label="Related investigations"
        pages={pages}
        busy={resource.isFetching}
        next={resource.isError ? null : (resource.data?.next_cursor ?? null)}
      />
    </section>
  );
}
