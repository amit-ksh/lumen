"use client";

import { useState } from "react";
import type { Outputs } from "../lib/api/client.ts";
import { ErrorPanel, Loading, useResource } from "./ui";
import {
  AlertTable,
  RecordPager,
  Reference,
  usePages,
  type Alert,
} from "./investigation-common";

export type Assignee =
  Outputs["investigation_assignees_api_v1_investigation_assignees_get"]["items"][number];

export function AlertPicker({
  selected,
  choose,
}: {
  selected?: Alert;
  choose: (item: Alert) => void;
}) {
  const [kind, setKind] = useState<Alert["kind"] | undefined>();
  const pages = usePages();
  const query = useResource("alerts_api_v1_alerts_get", {
    query: { kind, limit: 10, after: pages.after },
  });
  return (
    <section className="picker-panel" aria-labelledby="alert-picker-title">
      <h3 id="alert-picker-title" tabIndex={-1}>
        Choose an existing alert
      </h3>
      <p>
        Attachment records human correlation. Automatic incident membership
        stays available.
      </p>
      <label>
        Alert type
        <select
          value={kind ?? ""}
          onChange={(event) => {
            setKind(
              event.target.value
                ? (event.target.value as Alert["kind"])
                : undefined,
            );
            pages.reset();
          }}
        >
          <option value="">All alert types</option>
          <option value="network">Network</option>
          <option value="sensor">Sensor visibility</option>
          <option value="signal">Signal (DNS)</option>
        </select>
      </label>
      {selected && (
        <p className="selection-summary" role="status">
          <strong>Selected alert: {selected.title}</strong>
          <span className="cell-subtitle">
            {selected.kind} · <Reference value={selected.id} />
          </span>
        </p>
      )}
      {query.isPending || query.isFetching ? (
        <Loading text="Loading owned investigative alerts…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <p className="small">
            {query.data.items.length} alerts on this page
            {query.data.next_cursor ? "; more pages available" : ""}.
          </p>
          {query.data.items.length ? (
            <AlertTable
              items={query.data.items}
              actionLabel="Choose alert"
              choose={(ref) => {
                const item = query.data.items.find(
                  (candidate) =>
                    candidate.id === ref.id && candidate.kind === ref.kind,
                );
                if (item) choose(item);
              }}
            />
          ) : (
            <p>No alerts match this view.</p>
          )}
          <RecordPager
            label="Alert chooser"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}

export function AssigneePicker({
  selected,
  current,
  choose,
}: {
  selected: Assignee | null | undefined;
  current: string | null;
  choose: (person: Assignee | null) => void;
}) {
  const pages = usePages();
  const query = useResource(
    "investigation_assignees_api_v1_investigation_assignees_get",
    {
      query: { limit: 10, after: pages.after },
    },
  );
  return (
    <section className="picker-panel" aria-labelledby="assignee-picker-title">
      <h3 id="assignee-picker-title" tabIndex={-1}>
        Choose an assignee
      </h3>
      <p>
        Only active analysts and administrators in this workspace can be newly
        assigned.
      </p>
      {selected !== undefined && (
        <p className="selection-summary" role="status">
          Selected:{" "}
          <strong>
            {selected === null ? "Unassigned" : selected.display_name}
          </strong>
        </p>
      )}
      <label className="radio-choice">
        <input
          type="radio"
          name="assignee"
          value="unassigned"
          checked={selected === null}
          disabled={current === null}
          onChange={() => choose(null)}
        />
        Unassigned{current === null ? " · current assignment" : ""}
      </label>
      {query.isPending || query.isFetching ? (
        <Loading text="Loading eligible assignees…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <p className="small">
            {query.data.items.length} people on this page
            {query.data.next_cursor ? "; more pages available" : ""}.
          </p>
          {!query.data.items.length && <p>No eligible people on this page.</p>}
          {query.data.items.map((person) => (
            <label className="radio-choice" key={person.id}>
              <input
                type="radio"
                name="assignee"
                value={person.id}
                checked={selected?.id === person.id}
                disabled={person.id === current}
                onChange={() => choose(person)}
              />
              <span>
                {person.display_name}
                <span className="cell-subtitle">
                  {person.role}
                  {person.id === current ? " · current assignment" : ""}
                </span>
              </span>
            </label>
          ))}
          <RecordPager
            label="Assignee chooser"
            pages={pages}
            next={query.data.next_cursor}
          />
        </>
      )}
    </section>
  );
}
