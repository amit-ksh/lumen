"use client";

import { useState } from "react";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time, useResource } from "./ui";
import { RecordPager, usePages } from "./investigation-common";
import { ConfigurationRetentionReview } from "./configuration-retention-review";
import { ErasedConfiguration } from "./configuration-erasure";
import { MappingEditor } from "./mapping-editor";
import { BindingsPanel } from "./bindings-panel";
import { ExternalAttributesPanel } from "./external-attributes-panel";
import type { Mapping, MappingRevision } from "./identity-draft.ts";

export function MappingPanel({
  deviceId,
  selectSegment,
  archived = false,
}: {
  deviceId: string;
  selectSegment: (id: string) => void;
  archived?: boolean;
}) {
  const { session, state } = useSession();
  const pages = usePages();
  const [editing, setEditing] = useState<Mapping | "new">();
  const [ack, setAck] = useState<MappingRevision>();
  const query = useResource("mappings_api_v1_device_mappings_get", {
    query: { device_id: deviceId, limit: 10, after: pages.after },
  });
  const editable = state.user?.role === "admin" && !archived;
  function refresh() {
    setEditing(undefined);
    void session.queries.invalidateQueries({ refetchType: "none" });
    if (!pages.hasPrevious) void query.refetch();
    pages.reset();
  }
  function saved(revision: MappingRevision) {
    setAck(revision);
    refresh();
  }
  return (
    <>
      <section className="panel" aria-label="Static identity configuration">
        <div className="panel-heading">
          <h2>Static identity configuration</h2>
          {editable && (
            <button
              type="button"
              className="button secondary"
              onClick={() => setEditing("new")}
            >
              Create static mapping
            </button>
          )}
        </div>
        <p>
          Published approvals describe configuration. An IP address alone does
          not establish hardware identity. Overlapping mappings can leave
          identity ambiguous.
        </p>
        {ack && (
          <p className="form-notice" role="status">
            Mapping approval verified at publication version {ack.version}.
            Review its retained history; scheduled publication does not mean
            current event attribution.
          </p>
        )}
        {archived && (
          <p>
            Archived inventory retains its mapping history. New approvals are
            unavailable.
          </p>
        )}
        {query.isPending || query.isFetching ? (
          <Loading />
        ) : query.isError ? (
          <ErrorPanel error={query.error} retry={refresh} />
        ) : (
          <>
            {!query.data.items.length && (
              <p>No static mapping has been configured.</p>
            )}
            {query.data.items.map((mapping) => (
              <MappingHistory
                key={mapping.id + ":" + mapping.version}
                mapping={mapping}
                select={() => selectSegment(mapping.capture_segment_id)}
                edit={editable ? () => setEditing(mapping) : undefined}
              />
            ))}
            <RecordPager
              label="Static mappings"
              pages={pages}
              next={query.data.next_cursor}
            />
          </>
        )}
        {editing && (
          <MappingEditor
            deviceId={deviceId}
            mapping={editing === "new" ? undefined : editing}
            saved={saved}
            close={() => setEditing(undefined)}
            reconcile={refresh}
          />
        )}
      </section>
      <BindingsPanel deviceId={deviceId} archived={archived} />
      <ExternalAttributesPanel deviceId={deviceId} />
    </>
  );
}

function MappingHistory({
  mapping,
  select,
  edit,
}: {
  mapping: Mapping;
  select: () => void;
  edit?: () => void;
}) {
  const [versions, setVersions] = useState([0]);
  const [completedOperation, setCompletedOperation] = useState<string>();
  const metadata = useResource(
    "segment_detail_api_v1_capture_segments__segment_id__get",
    { path: { segment_id: mapping.capture_segment_id } },
  );
  const query = useResource(
    "mapping_history_api_v1_device_mappings__mapping_id__revisions_get",
    {
      path: { mapping_id: mapping.id },
      query: { limit: 5, after_version: versions.at(-1) },
    },
  );
  return (
    <div className="history-block">
      <h3>
        {metadata.isError || metadata.isFetching
          ? "Capture segment"
          : (metadata.data?.name ?? "Capture segment")}
      </h3>
      <p className="break-id">Segment {mapping.capture_segment_id}</p>
      <p className="break-id small">Mapping reference {mapping.id}</p>
      <p className="muted">
        Latest published version {mapping.version} · publication history, not a
        live identity verdict
      </p>
      {metadata.isError && (
        <ErrorPanel
          error={metadata.error}
          retry={() => void metadata.refetch()}
        />
      )}
      <div className="record-tags">
        <button className="text-button" onClick={select}>
          Review baseline in this segment →
        </button>
        {edit && mapping.version < 2 ** 31 - 1 && (
          <button type="button" className="button secondary" onClick={edit}>
            Draft mapping revision
          </button>
        )}
      </div>
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          {query.data.items.map((revision) => (
            <article className="history-item" key={revision.id}>
              <div className="inline-facts">
                {"address" in revision && (
                  <strong className="endpoint">{revision.address}</strong>
                )}
                <span className="pill neutral">
                  v{revision.version} · {revision.state}
                </span>
              </div>
              {"identity_confidence" in revision && (
                <p>
                  Configured identity confidence:{" "}
                  <strong>{revision.identity_confidence}</strong>
                </p>
              )}
              <p className="small">
                Effective from <Time value={revision.effective_from} />
                {revision.effective_until && (
                  <>
                    {" "}
                    until <Time value={revision.effective_until} />
                  </>
                )}
              </p>
              <p className="small">
                Recorded <Time value={revision.recorded_at} /> · Author{" "}
                <span className="break-id">{revision.actor_user_id}</span>
              </p>
              {"erasure_id" in revision ? (
                <ErasedConfiguration
                  operationId={revision.erasure_id}
                  autoOpen={revision.erasure_id === completedOperation}
                  scope={{
                    kind: "mapping",
                    parentId: mapping.id,
                    revisionId: revision.id,
                    version: revision.version,
                  }}
                />
              ) : (
                <>
                  <p>{revision.rationale}</p>
                  <ConfigurationRetentionReview
                    kind="mapping"
                    parentId={mapping.id}
                    revisionId={revision.id}
                    deviceId={mapping.device_id}
                    segmentId={mapping.capture_segment_id}
                    version={revision.version}
                    onErased={(value) => {
                      setCompletedOperation(value.id);
                      void query.refetch();
                    }}
                  />
                </>
              )}
            </article>
          ))}
          <nav
            className="pagination"
            aria-label={"Mapping " + mapping.id + " history pages"}
          >
            <button
              type="button"
              className="button secondary"
              disabled={versions.length === 1}
              onClick={() => setVersions((old) => old.slice(0, -1))}
            >
              Previous mapping history page
            </button>
            <button
              type="button"
              className="button secondary"
              disabled={query.data.next_version === null}
              onClick={() =>
                setVersions((old) =>
                  query.data.next_version === null
                    ? old
                    : [...old, query.data.next_version],
                )
              }
            >
              Next mapping history page
            </button>
          </nav>
        </>
      )}
    </div>
  );
}
