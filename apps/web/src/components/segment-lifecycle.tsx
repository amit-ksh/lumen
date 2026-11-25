"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import type { components } from "../lib/api/generated/schema.d.ts";
import { ApiFailure } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";

type Segment = components["schemas"]["SegmentView"];
export type SegmentMode = "edit" | "archive" | "restore";

const copy: Record<
  SegmentMode,
  { title: string; note: string; action: string }
> = {
  edit: {
    title: "Edit capture segment",
    note: "Changes the declared documentation only. Existing events, mappings and alerts keep the segment they were attributed to, and each change is kept in the revision history.",
    action: "Save segment",
  },
  archive: {
    title: "Archive capture segment",
    note: "An archived segment accepts no new mappings, sensors, bindings or baselines. Existing history and evidence stay readable. Archiving does not change any sensor or stop ingestion.",
    action: "Archive segment",
  },
  restore: {
    title: "Restore capture segment",
    note: "The segment will accept new mappings, sensors, bindings and baselines again.",
    action: "Restore segment",
  },
};

export function SegmentLifecycleDialog({
  segment,
  mode,
  close,
}: {
  segment: Segment;
  mode: SegmentMode;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { session } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const reconcile =
    error instanceof ApiFailure &&
    (error.outcome === "unknown" || error.code === "conflict");
  useEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    return () => {
      element?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || reconcile) return;
    const data = new FormData(event.currentTarget);
    const path = { segment_id: segment.id };
    setPending(true);
    setError(undefined);
    try {
      if (mode === "edit")
        await session.request(
          "update_segment_api_v1_capture_segments__segment_id__patch",
          {
            path,
            body: {
              version: segment.version,
              name: String(data.get("name")).trim(),
              description: String(data.get("description")).trim(),
              capture_scope: String(data.get("capture_scope")).trim(),
            },
          },
        );
      else
        await session.request(
          mode === "archive"
            ? "archive_segment_api_v1_capture_segments__segment_id__archive_post"
            : "restore_segment_api_v1_capture_segments__segment_id__restore_post",
          {
            path,
            body: {
              version: segment.version,
              rationale: String(data.get("rationale")).trim(),
            },
          },
        );
      close();
      await session.queries.invalidateQueries();
    } catch (problem) {
      setError(problem);
    } finally {
      setPending(false);
    }
  }
  const text = copy[mode];
  return (
    <dialog
      ref={dialog}
      aria-labelledby="segment-editor-heading"
      className="editor-dialog"
      onCancel={(event) => {
        if (pending) event.preventDefault();
        else close();
      }}
    >
      <form onSubmit={submit}>
        <p className="eyebrow">Capture context administration</p>
        <h2 id="segment-editor-heading">{text.title}</h2>
        <p className="muted">{text.note}</p>
        {mode === "edit" ? (
          <>
            <label>
              Segment name
              <input
                name="name"
                required
                maxLength={100}
                defaultValue={segment.name}
              />
            </label>
            <label>
              Description
              <textarea
                name="description"
                maxLength={500}
                rows={3}
                defaultValue={segment.description}
              />
            </label>
            <label>
              Declared capture scope
              <textarea
                name="capture_scope"
                required
                minLength={10}
                maxLength={500}
                rows={4}
                defaultValue={segment.capture_scope}
              />
            </label>
            <p className="small muted">
              The stable slug cannot change. The declared scope is
              documentation; it does not verify traffic visibility.
            </p>
          </>
        ) : (
          <label>
            {mode === "archive"
              ? "Reason for archiving"
              : "Reason for restoring"}
            <textarea
              name="rationale"
              minLength={10}
              maxLength={500}
              required
              rows={4}
            />
          </label>
        )}
        <ActionError error={error} />
        {reconcile && (
          <button
            className="button secondary"
            type="button"
            onClick={() => {
              close();
              void session.queries.invalidateQueries();
            }}
          >
            Refresh and review
          </button>
        )}
        <div className="form-actions">
          <button
            className="button secondary"
            type="button"
            onClick={close}
            disabled={pending}
          >
            Cancel
          </button>
          <button className="button" disabled={pending || reconcile}>
            {pending ? "Saving…" : text.action}
          </button>
        </div>
      </form>
    </dialog>
  );
}

const changeLabels = {
  created: "Created",
  updated: "Edited",
  archived: "Archived",
  restored: "Restored",
} as const;

export function SegmentHistory({ segment }: { segment: Segment }) {
  const query = useResource(
    "segment_history_api_v1_capture_segments__segment_id__revisions_get",
    { path: { segment_id: segment.id }, query: { limit: 50 } },
  );
  return (
    <section
      className="segment-history"
      aria-label={`Revision history for ${segment.name}`}
    >
      <h4>Revision history</h4>
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : !query.data.items.length ? (
        <p className="small muted">
          No changes since creation. The segment is at version {segment.version}
          .
        </p>
      ) : (
        <ol>
          {query.data.items.map((revision) => (
            <li key={revision.id} className="history-item">
              <strong>
                v{revision.version} · {changeLabels[revision.change]}
              </strong>{" "}
              <Time value={revision.effective_from} />
              <p className="small">
                {revision.name}
                {revision.description ? ` · ${revision.description}` : ""}
              </p>
              <p className="small muted">{revision.capture_scope}</p>
              {revision.rationale && (
                <p className="small muted">Reason: {revision.rationale}</p>
              )}
            </li>
          ))}
        </ol>
      )}
      {query.data?.next_version && (
        <p className="small muted">Showing the first 50 revisions.</p>
      )}
    </section>
  );
}
