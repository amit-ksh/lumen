"use client";

import { useEffect, useRef, useState } from "react";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time, useResource } from "./ui";
import { RecordPager, usePages } from "./investigation-common";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
  type ConfigurationGate,
} from "./configuration-dialog";
import {
  buildMappingIntent,
  mappingDraft,
  sendMappingIntent,
  type Device,
  type Mapping,
  type MappingDraft,
  type MappingRevision,
  type Segment,
} from "./identity-draft.ts";

type Props = {
  deviceId: string;
  mapping?: Mapping;
  saved: (revision: MappingRevision) => void;
  close: () => void;
  reconcile: () => void;
};
export function MappingEditor(props: Props) {
  return (
    <ConfigurationDialog
      title={
        props.mapping
          ? "Publish static mapping revision"
          : "Create static mapping"
      }
      close={props.close}
      reconcile={props.reconcile}
    >
      <MappingLoader {...props} />
    </ConfigurationDialog>
  );
}

function MappingLoader(props: Props) {
  const gate = useConfigurationGate();
  const { state } = useSession();
  const [selection, setSelection] = useState("");
  const [chosen, setChosen] = useState("");
  const pages = usePages();
  // Fresh editor validation must not refetch/unmount its owning device screen.
  const device = useResource(
    "device_detail_api_v1_devices__device_id__get",
    { path: { device_id: props.deviceId } },
    true,
    "configuration-review",
  );
  const parent = useResource(
    "mapping_detail_api_v1_device_mappings__mapping_id__get",
    { path: { mapping_id: props.mapping?.id ?? "" } },
    !!props.mapping,
  );
  const choices = useResource(
    "segments_api_v1_capture_segments_get",
    { query: { limit: 10, after: pages.after } },
    !props.mapping && !chosen,
  );
  const segmentId = props.mapping
    ? (parent.data?.capture_segment_id ?? "")
    : chosen;
  const segment = useResource(
    "segment_detail_api_v1_capture_segments__segment_id__get",
    { path: { segment_id: segmentId } },
    !!segmentId,
  );
  const history = useResource(
    "mapping_history_api_v1_device_mappings__mapping_id__revisions_get",
    {
      path: { mapping_id: props.mapping?.id ?? "" },
      query: {
        limit: 1,
        after_version: Math.max(0, (parent.data?.version ?? 1) - 1),
      },
    },
    !!props.mapping && !!parent.data,
  );
  function unavailable(message: string) {
    return (
      <>
        <p className="form-notice" role="alert">
          {message}
        </p>
        <button className="button secondary" onClick={gate.review}>
          Refresh and review
        </button>
      </>
    );
  }
  if (device.isPending || device.isFetching)
    return <Loading text="Checking the current inventory scope…" />;
  if (device.isError)
    return (
      <>
        <ErrorPanel error={device.error} retry={() => void device.refetch()} />
        <button className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
      </>
    );
  if (
    device.data.id !== props.deviceId ||
    device.data.tenant_id !== state.user?.tenant_id
  )
    return unavailable("This inventory scope could not be confirmed.");
  if (device.data.archived_at)
    return unavailable(
      "This inventory record is archived. New mapping approvals are unavailable.",
    );
  if (props.mapping) {
    if (parent.isError || history.isError)
      return (
        <>
          <ErrorPanel
            error={parent.error ?? history.error}
            retry={() => {
              void parent.refetch();
              void history.refetch();
            }}
          />
          <button className="button secondary" onClick={gate.leave}>
            Cancel
          </button>
        </>
      );
    if (
      parent.isPending ||
      parent.isFetching ||
      history.isPending ||
      history.isFetching
    )
      return <Loading text="Loading the latest published mapping…" />;
    if (
      parent.data.id !== props.mapping.id ||
      parent.data.tenant_id !== state.user?.tenant_id ||
      parent.data.device_id !== props.deviceId ||
      parent.data.capture_segment_id !== props.mapping.capture_segment_id ||
      parent.data.version < props.mapping.version
    )
      return unavailable(
        "The published mapping does not match the selected device and capture segment.",
      );
    const latest = history.data.items[0];
    if (
      !latest ||
      "erasure_id" in latest ||
      history.data.next_version !== null ||
      latest.mapping_id !== parent.data.id ||
      latest.version !== parent.data.version ||
      latest.tenant_id !== state.user?.tenant_id
    )
      return unavailable(
        "The latest mapping revision could not be confirmed. Refresh before drafting.",
      );
    if (parent.data.version >= 2 ** 31 - 1)
      return unavailable("This mapping reached its publication version limit.");
  } else if (!chosen) {
    return (
      <>
        <p>
          <strong>
            {device.data.asset_tag} · {device.data.name}
          </strong>
        </p>
        <p>
          Choose the immutable capture-segment binding for this mapping. Capture
          scopes are documented in Capture segments.
        </p>
        {choices.isPending || choices.isFetching ? (
          <Loading />
        ) : choices.isError ? (
          <ErrorPanel
            error={choices.error}
            retry={() => void choices.refetch()}
          />
        ) : (
          <>
            <label>
              Mapping capture segment
              <select
                value={selection}
                onChange={(event) => setSelection(event.target.value)}
              >
                <option value="">Choose a capture segment</option>
                {selection &&
                  !choices.data.items.some((item) => item.id === selection) && (
                    <option value={selection}>
                      Selected capture scope · {selection}
                    </option>
                  )}
                {choices.data.items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} · {item.slug}
                  </option>
                ))}
              </select>
            </label>
            {!choices.data.items.length && (
              <p>No capture segments on this page.</p>
            )}
            <RecordPager
              label="Mapping capture choices"
              pages={pages}
              next={choices.data.next_cursor}
            />
          </>
        )}
        <div className="dialog-actions">
          <button className="button secondary" onClick={gate.leave}>
            Cancel
          </button>
          <button
            className="button"
            disabled={
              !selection ||
              choices.isError ||
              choices.isFetching ||
              choices.isPending
            }
            onClick={() => setChosen(selection)}
          >
            Use this capture scope
          </button>
        </div>
      </>
    );
  }
  if (segment.isPending || segment.isFetching)
    return <Loading text="Checking the exact capture scope…" />;
  if (segment.isError)
    return (
      <>
        <ErrorPanel
          error={segment.error}
          retry={() => void segment.refetch()}
        />
        <button className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
      </>
    );
  if (
    segment.data.id !== segmentId ||
    segment.data.tenant_id !== state.user?.tenant_id
  )
    return unavailable("The capture scope could not be confirmed.");
  const latest = props.mapping ? history.data?.items[0] : undefined;
  return (
    <MappingForm
      device={device.data}
      segment={segment.data}
      parent={props.mapping ? parent.data : undefined}
      source={latest && !("erasure_id" in latest) ? latest : undefined}
      gate={gate}
      saved={props.saved}
    />
  );
}

function MappingForm({
  device,
  segment,
  parent,
  source,
  gate,
  saved,
}: {
  device: Device;
  segment: Segment;
  parent?: Mapping;
  source?: MappingRevision;
  gate: ConfigurationGate;
  saved: (revision: MappingRevision) => void;
}) {
  const { session } = useSession();
  const [draft, setDraft] = useState(() => mappingDraft(source));
  const flow = useConfigurationFlow(
    gate,
    (intent: ReturnType<typeof buildMappingIntent>) =>
      sendMappingIntent(session, intent),
    saved,
  );
  const editor = useRef<HTMLFormElement>(null);
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (flow.intent) reviewHeading.current?.focus();
    else editor.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [flow.intent]);
  useEffect(() => {
    editor.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, []);
  function change<K extends keyof MappingDraft>(
    name: K,
    value: MappingDraft[K],
  ) {
    setDraft((old) => ({ ...old, [name]: value }));
  }
  return (
    <>
      <div className="form-notice">
        <strong>
          {device.asset_tag} · {device.name}
        </strong>
        <p>
          Capture segment: {segment.name} · {segment.capture_scope}
        </p>
      </div>
      {source && (
        <p className="small">
          Draft source: latest published version {source.version} ·{" "}
          {source.state}. Effective from <Time value={source.effective_from} />.
          Publication state alone is not current event attribution.
        </p>
      )}
      {flow.validation && (
        <p className="form-notice" role="alert">
          {flow.validation}
        </p>
      )}
      {flow.intent ? (
        <form onSubmit={flow.publish} aria-busy={flow.pending}>
          <h3 ref={reviewHeading} tabIndex={-1}>
            Review static identity approval
          </h3>
          <dl className="record-facts">
            <div>
              <dt>Host IP</dt>
              <dd className="endpoint">{flow.intent.args.body.address}</dd>
            </div>
            <div>
              <dt>Configured identity confidence</dt>
              <dd>{flow.intent.args.body.identity_confidence}</dd>
            </div>
            <div>
              <dt>Publication state</dt>
              <dd>
                {"state" in flow.intent.args.body
                  ? flow.intent.args.body.state
                  : "active"}
              </dd>
            </div>
            <div>
              <dt>Expected publication</dt>
              <dd>
                {parent
                  ? `Version ${parent.version}; next ${parent.version + 1}`
                  : "New mapping · version 1"}
              </dd>
            </div>
            <div>
              <dt>Effective start</dt>
              <dd>
                {flow.intent.args.body.effective_from ?? "Server record time"}
              </dd>
            </div>
            <div>
              <dt>Exclusive effective end</dt>
              <dd>
                {flow.intent.args.body.effective_until ?? "No scheduled end"}
              </dd>
            </div>
          </dl>
          <p>{flow.intent.args.body.rationale}</p>
          <p>
            Overlapping mappings can make identity ambiguous, including multiple
            mappings for the same device. Configured confidence is an
            administrative assertion, not verified hardware identity. Stored
            event and alert attribution remains unchanged.
          </p>
          <p>
            A later revision can supersede a scheduled change. Retirement or
            expiry never restores an earlier revision.
          </p>
          <ConfigurationConsent
            pending={flow.pending}
            error={flow.error}
            label={parent ? "Approve mapping revision" : "Approve new mapping"}
            edit={flow.edit}
            gate={gate}
          />
        </form>
      ) : (
        <form
          ref={editor}
          onSubmit={(event) =>
            flow.prepare(event, () =>
              buildMappingIntent(device, segment, draft, parent),
            )
          }
        >
          <div className="baseline-fields">
            <label>
              Mapping host IP
              <input
                value={draft.address}
                onChange={(event) => change("address", event.target.value)}
                required
                maxLength={45}
              />
            </label>
            <label>
              Configured identity confidence
              <select
                value={draft.confidence}
                required
                onChange={(event) =>
                  change(
                    "confidence",
                    event.target.value as MappingDraft["confidence"],
                  )
                }
              >
                <option value="">Choose confidence</option>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High · configured assertion</option>
              </select>
            </label>
            <label>
              Mapping publication state
              <select
                value={draft.state}
                onChange={(event) =>
                  change("state", event.target.value as MappingDraft["state"])
                }
              >
                <option value="active">Active</option>
                <option value="retired" disabled={!parent}>
                  Retired
                </option>
              </select>
            </label>
            <label>
              Mapping effective start (UTC, optional)
              <input
                value={draft.start}
                onChange={(event) => change("start", event.target.value)}
                placeholder="2030-01-01T12:00:00Z"
                maxLength={40}
              />
            </label>
            <label>
              Mapping effective end (UTC, optional)
              <input
                value={draft.end}
                onChange={(event) => change("end", event.target.value)}
                placeholder="2030-12-31T12:00:00Z"
                maxLength={40}
              />
            </label>
          </div>
          <p className="small">
            Leave start blank for the server record time. Explicit starts must
            be future UTC times; the server rejects backdating. End is
            exclusive. Start and record time are separate for scheduled
            approvals.
          </p>
          <label>
            Mapping approval rationale
            <input
              value={draft.rationale}
              onChange={(event) => change("rationale", event.target.value)}
              required
              minLength={10}
              maxLength={2000}
            />
          </label>
          <p className="small">
            10–500 readable characters. Device and capture-segment bindings are
            immutable; a different binding requires another mapping.
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={gate.leave}
            >
              Cancel
            </button>
            <button className="button">Review mapping approval</button>
          </div>
        </form>
      )}
    </>
  );
}
