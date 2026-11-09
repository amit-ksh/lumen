"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time, useResource } from "./ui";
import { RecordPager, usePages } from "./investigation-common";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import {
  buildSensorChange,
  buildSensorCreate,
  sameSensorBinding,
  sendSensorIntent,
  type Sensor,
  type SensorAction,
  type SensorDraft,
  type SensorIntent,
  type SensorReceipt,
} from "./sensor-intent.ts";
import type { Segment } from "./identity-draft.ts";

export function SensorEditor({
  sensor,
  action,
  close,
  reconcile,
  saved,
}: (
  { sensor: Sensor; action: SensorAction } | { sensor?: never; action?: never }
) & {
  close: () => void;
  reconcile: () => void;
  saved: (sensor: Sensor) => void;
}) {
  // Only safe metadata leaves the owning form; raw delivery never reaches a cache.
  const [ack, setAck] = useState<Sensor>();
  const title = !sensor
    ? "Register sensor"
    : action === "rename"
      ? "Rename sensor"
      : action === "rotate"
        ? "Rotate sensor credential"
        : "Revoke sensor credential";
  return (
    <ConfigurationDialog
      title={title}
      description="Synthetic lab administration only. Registration and credential changes do not establish capture coverage or device availability."
      close={close}
      reconcile={() => (ack ? saved(ack) : reconcile())}
    >
      <SensorLoader selected={sensor} action={action} received={setAck} />
    </ConfigurationDialog>
  );
}

function SensorLoader({
  selected,
  action,
  received,
}: {
  selected?: Sensor;
  action?: SensorAction;
  received: (sensor: Sensor) => void;
}) {
  const gate = useConfigurationGate();
  const { state } = useSession();
  const [selection, setSelection] = useState("");
  const [chosen, setChosen] = useState("");
  const pages = usePages();
  const current = useResource(
    "sensor_detail_api_v1_sensors__sensor_id__get",
    { path: { sensor_id: selected?.id ?? "" } },
    !!selected,
    "configuration-review",
  );
  const choices = useResource(
    "segments_api_v1_capture_segments_get",
    { query: { limit: 10, after: pages.after } },
    !selected && !chosen,
  );
  const segmentId = selected
    ? (current.data?.capture_segment_id ?? "")
    : chosen;
  const segment = useResource(
    "segment_detail_api_v1_capture_segments__segment_id__get",
    { path: { segment_id: segmentId } },
    !!segmentId,
  );
  if (selected) {
    if (current.isError)
      return (
        <>
          <ErrorPanel
            error={current.error}
            retry={() => void current.refetch()}
          />
          <button className="button secondary" onClick={gate.leave}>
            Cancel
          </button>
        </>
      );
    if (current.isPending || current.isFetching)
      return <Loading text="Checking the current sensor registry…" />;
    if (
      current.data.tenant_id !== state.user?.tenant_id ||
      !action ||
      !sameSensorBinding(current.data, selected) ||
      current.data.version < selected.version ||
      current.data.version >= 2 ** 31 - 1
    )
      return (
        <>
          <p className="form-notice" role="alert">
            The current sensor binding or version could not be confirmed.
          </p>
          <button className="button" onClick={gate.review}>
            Refresh and review
          </button>
        </>
      );
  } else if (!chosen)
    return (
      <>
        <p>
          Choose the immutable capture-segment binding. Registering a sensor
          documents configuration; it starts no capture.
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
              Sensor capture segment
              <select
                value={selection}
                onChange={(event) => setSelection(event.target.value)}
              >
                <option value="">Choose a capture segment</option>
                {selection &&
                  !choices.data.items.some((item) => item.id === selection) && (
                    <option value={selection}>
                      Selected scope · {selection}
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
              label="Sensor capture choices"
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
              choices.isPending ||
              choices.isFetching ||
              choices.isError
            }
            onClick={() => setChosen(selection)}
          >
            Use this sensor scope
          </button>
        </div>
      </>
    );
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
  if (segment.isPending || segment.isFetching)
    return <Loading text="Checking the exact capture scope…" />;
  if (
    segment.data.id !== segmentId ||
    segment.data.tenant_id !== state.user?.tenant_id ||
    (selected && current.data?.capture_scope !== segment.data.capture_scope)
  )
    return (
      <>
        <p className="form-notice" role="alert">
          The current capture scope could not be confirmed.
        </p>
        <button className="button" onClick={gate.review}>
          Refresh and review
        </button>
      </>
    );
  return (
    <SensorForm
      source={selected ? current.data : undefined}
      action={action}
      segment={segment.data}
      received={received}
    />
  );
}

function SensorForm({
  source,
  action,
  segment,
  received,
}: {
  source?: Sensor;
  action?: SensorAction;
  segment: Segment;
  received: (sensor: Sensor) => void;
}) {
  const { session, state } = useSession();
  const gate = useConfigurationGate();
  const [draft, setDraft] = useState<SensorDraft>({
    slug: "",
    name: source?.name ?? "",
    mode: "fixture",
    sensorInterface: "",
  });
  const [rationale, setRationale] = useState("");
  const [receipt, setReceipt] = useState<SensorReceipt>();
  const editor = useRef<HTMLFormElement>(null),
    review = useRef<HTMLHeadingElement>(null);
  const flow = useConfigurationFlow(
    gate,
    (intent: SensorIntent) => sendSensorIntent(session, intent),
    (result) => {
      setReceipt(result);
      received(result.sensor);
    },
  );
  useEffect(() => {
    if (flow.intent) review.current?.focus();
    else editor.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [flow.intent]);
  function change<K extends keyof SensorDraft>(key: K, value: SensorDraft[K]) {
    setDraft((old) => ({ ...old, [key]: value }));
  }
  if (receipt)
    return (
      <CredentialDelivery
        receipt={receipt}
        discard={() => setReceipt({ sensor: receipt.sensor })}
      />
    );
  return (
    <>
      <div className="form-notice">
        <strong>
          {source
            ? source.name + " · " + source.slug
            : "New sensor registration"}
        </strong>
        <p>
          Capture segment: {segment.name} · {segment.capture_scope}
        </p>
      </div>
      {source && (
        <p className="small">
          Registry version {source.version} · declared {source.capture_mode} ·
          interface {source.sensor_interface ?? "not declared"}. Bindings and
          original identity/contact history remain unchanged.
        </p>
      )}
      {flow.validation && (
        <p className="form-notice" role="alert">
          {flow.validation}
        </p>
      )}
      {flow.intent ? (
        <form onSubmit={flow.publish} aria-busy={flow.pending}>
          <h3 ref={review} tabIndex={-1}>
            Review sensor administration
          </h3>
          <dl className="record-facts">
            <div>
              <dt>Operation</dt>
              <dd>
                {flow.intent.kind === "create"
                  ? "Register and issue one-time credential"
                  : flow.intent.kind === "rename"
                    ? "Update registry display name"
                    : flow.intent.kind === "rotate"
                      ? "Rotate MediGuard credential"
                      : "Revoke MediGuard credential"}
              </dd>
            </div>
            <div>
              <dt>Sensor name</dt>
              <dd>
                {"name" in flow.intent.args.body
                  ? flow.intent.args.body.name
                  : source?.name}
              </dd>
            </div>
            <div>
              <dt>Registry version</dt>
              <dd>
                {source
                  ? `Current ${source.version}; server checks this version`
                  : "New sensor · version 1"}
              </dd>
            </div>
            <div>
              <dt>Stable slug</dt>
              <dd>{source?.slug ?? draft.slug.trim()}</dd>
            </div>
            <div>
              <dt>Declared capture mode</dt>
              <dd>{source?.capture_mode ?? draft.mode}</dd>
            </div>
            <div>
              <dt>Declared interface</dt>
              <dd>
                {source?.sensor_interface ??
                  (source
                    ? "Not declared"
                    : draft.sensorInterface.trim() || "Not declared")}
              </dd>
            </div>
          </dl>
          {"rationale" in flow.intent.args.body && (
            <p>{flow.intent.args.body.rationale}</p>
          )}
          {(flow.intent.kind === "create" || flow.intent.kind === "rotate") && (
            <p>
              A one-time credential is delivered only after the response and
              current registry are confirmed. Lost responses cannot be
              retrieved; review current records and explicitly rotate again if
              necessary.
            </p>
          )}
          {(flow.intent.kind === "rotate" || flow.intent.kind === "revoke") && (
            <p>
              The previous MediGuard credential becomes unusable for new
              submissions. This does not control a medical device, remove its
              evidence or change its stable sensor identity.
            </p>
          )}
          {flow.intent.kind === "rename" &&
            source?.name === draft.name.trim() && (
              <p>
                The name is unchanged. The server may retain the current version
                without a new mutation.
              </p>
            )}
          {flow.intent.kind === "revoke" &&
            source?.credential_status === "revoked" && (
              <p>
                The current credential is already revoked; the server may retain
                the version.
              </p>
            )}
          <p>
            Capture mode and interface are declarations. Registration or
            credential changes do not start capture or establish supported live
            coverage.
          </p>
          <ConfigurationConsent
            approvalLabel="I approve this sensor scope and registry or credential change."
            pending={flow.pending}
            error={flow.error}
            label={
              flow.intent.kind === "create"
                ? "Approve sensor registration"
                : flow.intent.kind === "rename"
                  ? "Approve sensor name"
                  : flow.intent.kind === "rotate"
                    ? "Approve credential rotation"
                    : "Approve credential revocation"
            }
            edit={flow.edit}
            gate={gate}
          />
        </form>
      ) : (
        <form
          ref={editor}
          onSubmit={(event) =>
            flow.prepare(event, () =>
              source && action
                ? buildSensorChange(
                    source,
                    action,
                    action === "rename" ? draft.name : rationale,
                  )
                : buildSensorCreate(state.user!.tenant_id, segment, draft),
            )
          }
        >
          {(!source || action === "rename") && (
            <label>
              Sensor display name
              <input
                value={draft.name}
                onChange={(event) => change("name", event.target.value)}
                required
                maxLength={400}
              />
            </label>
          )}
          {!source && (
            <div className="baseline-fields">
              <label>
                Stable sensor slug
                <input
                  value={draft.slug}
                  onChange={(event) => change("slug", event.target.value)}
                  required
                  minLength={2}
                  maxLength={63}
                  pattern="[a-z][a-z0-9-]*"
                />
              </label>
              <label>
                Declared capture mode
                <select
                  value={draft.mode}
                  onChange={(event) =>
                    change("mode", event.target.value as SensorDraft["mode"])
                  }
                >
                  <option value="fixture">Reviewed synthetic fixture</option>
                  <option value="pcap_replay">
                    Declared synthetic PCAP replay
                  </option>
                  <option value="live">
                    Declared live mode · capture remains gated
                  </option>
                </select>
              </label>
              <label>
                Declared sensor interface (optional)
                <input
                  value={draft.sensorInterface}
                  onChange={(event) =>
                    change("sensorInterface", event.target.value)
                  }
                  maxLength={400}
                  placeholder="fictional-lab0"
                />
              </label>
            </div>
          )}
          {source && action !== "rename" && (
            <label>
              Credential change rationale
              <input
                value={rationale}
                onChange={(event) => setRationale(event.target.value)}
                required
                minLength={10}
                maxLength={2000}
              />
            </label>
          )}
          <p className="small">
            Use synthetic lab names only: up to 100 readable characters for
            names/interfaces, 10–500 for rationale. Stable slug, scope, mode and
            interface cannot be edited later.
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={gate.leave}
            >
              Cancel
            </button>
            <button className="button">Review sensor administration</button>
          </div>
        </form>
      )}
    </>
  );
}

function CredentialDelivery({
  receipt,
  discard,
}: {
  receipt: SensorReceipt;
  discard: () => void;
}) {
  const { session } = useSession();
  const gate = useConfigurationGate();
  const [revealed, setRevealed] = useState(false),
    [copy, setCopy] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const credentialId = useId();
  useEffect(() => {
    heading.current?.focus();
  }, [receipt.token]);
  async function copyCredential() {
    const access = session.getSnapshot();
    if (
      !receipt.token ||
      !revealed ||
      access.status !== "ready" ||
      access.user?.role !== "admin" ||
      access.user.tenant_id !== receipt.sensor.tenant_id
    )
      return;
    try {
      await navigator.clipboard.writeText(receipt.token);
      setCopy(
        "Credential copied. The operating system clipboard is outside this app.",
      );
    } catch {
      setCopy(
        "Clipboard unavailable. Select the revealed credential and copy it manually.",
      );
    }
  }
  return (
    <section aria-label="Sensor administration result">
      <h3 ref={heading} tabIndex={-1}>
        Sensor registry response confirmed
      </h3>
      <p>
        {receipt.sensor.name} · {receipt.sensor.slug} · version{" "}
        {receipt.sensor.version}
      </p>
      <p>
        Created <Time value={receipt.sensor.created_at} />. MediGuard credential
        status: {receipt.sensor.credential_status.replaceAll("_", " ")}.
      </p>
      {receipt.token ? (
        <>
          <p>
            This delivery is available only in this dialog. It has not been
            saved in browser storage. Token format and registry checks do not
            prove machine contact; no test heartbeat is sent by this screen.
          </p>
          {revealed ? (
            <>
              <label htmlFor={credentialId}>One-time sensor credential</label>
              <textarea
                id={credentialId}
                readOnly
                value={receipt.token}
                rows={4}
                autoComplete="off"
                spellCheck={false}
              />
            </>
          ) : (
            <p role="status">One-time credential hidden.</p>
          )}
          <div className="record-tags">
            {!revealed && (
              <button className="button" onClick={() => setRevealed(true)}>
                Reveal credential once
              </button>
            )}
            {revealed && (
              <button
                className="button secondary"
                onClick={() => void copyCredential()}
              >
                Copy credential
              </button>
            )}
            <button className="button secondary" onClick={discard}>
              Discard credential view
            </button>
          </div>
          <p className="small">
            Copy it only to the approved synthetic lab forwarder. Discarding or
            closing removes this app view; it cannot be revealed again.
            Clipboard contents are not automatically cleared.
          </p>
        </>
      ) : (
        <p>
          No raw credential remains in this view. Credentials cannot be
          retrieved later; any new issuance requires an explicit rotation.
        </p>
      )}
      {!!copy && <p role="status">{copy}</p>}
      <div className="dialog-actions">
        <button className="button" onClick={gate.review}>
          Close and refresh registry
        </button>
      </div>
    </section>
  );
}
