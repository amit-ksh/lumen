"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { ApiFailure } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";
import { RecordPager, usePages } from "./investigation-common";
import {
  buildPublication,
  checkPublicationReceipt,
  initialDraft,
  PolicyValidation,
  type BaselineDraft,
  type BaselineSnapshot,
  type Publication,
  type ServiceDraft,
} from "./baseline-draft";

type Props = {
  deviceId: string;
  segment: string;
  baseline: string | null;
  version: number;
  saved: (revision: BaselineSnapshot) => void;
  close: () => void;
  review: () => void;
};

export function BaselineEditor(props: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    return () => {
      element?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  // A sent publication requires current-state review even when Escape is used.
  const sent = useRef(false);
  const locked = useRef(false);
  function begin() {
    if (locked.current || sent.current) return false;
    locked.current = true;
    sent.current = true;
    return true;
  }
  function finish() {
    locked.current = false;
  }
  function leave() {
    if (locked.current) return;
    if (sent.current) props.review();
    else props.close();
  }
  return (
    <dialog
      ref={dialog}
      aria-labelledby={heading}
      className="editor-dialog baseline-editor"
      onCancel={(event) => {
        event.preventDefault();
        leave();
      }}
    >
      <p className="eyebrow">Administrator approval</p>
      <h2 id={heading}>Publish approved baseline</h2>
      <p>
        Configuration for this device and capture segment only. No device action
        or automatic learning occurs.
      </p>
      <p className="small">
        Expected publication version {props.version}. Synthetic lab information
        only.
      </p>
      <DraftLoader {...props} begin={begin} finish={finish} leave={leave} />
    </dialog>
  );
}

function DraftLoader(
  props: Props & {
    begin: () => boolean;
    finish: () => void;
    leave: () => void;
  },
) {
  const { state } = useSession();
  const device = useResource(
    "device_detail_api_v1_devices__device_id__get",
    { path: { device_id: props.deviceId } },
    true,
    "configuration-review",
  );
  const segment = useResource(
    "segment_detail_api_v1_capture_segments__segment_id__get",
    { path: { segment_id: props.segment } },
  );
  const latest = useResource(
    "history_api_v1_devices__device_id__baseline_revisions_get",
    {
      path: { device_id: props.deviceId },
      query: {
        capture_segment_id: props.segment,
        after_version: Math.max(0, props.version - 1),
        limit: 1,
      },
    },
    props.version > 0,
  );
  const header = latest.data?.items[0];
  const source = useResource(
    "detail_api_v1_baselines__baseline_id__revisions__revision_id__get",
    {
      path: {
        baseline_id: props.baseline ?? "",
        revision_id: header?.id ?? "",
      },
    },
    props.version > 0 &&
      !!header &&
      !("erasure_id" in header) &&
      header.version === props.version &&
      header.baseline_id === props.baseline,
  );
  if (props.version > 0) {
    if (latest.isPending || latest.isFetching)
      return <Loading text="Checking the latest published revision…" />;
    if (latest.isError)
      return (
        <>
          <ErrorPanel
            error={latest.error}
            retry={() => void latest.refetch()}
          />
          <button className="button secondary" onClick={props.leave}>
            Cancel
          </button>
        </>
      );
    if (
      !header ||
      "erasure_id" in header ||
      header.version !== props.version ||
      header.baseline_id !== props.baseline
    )
      return (
        <>
          <p role="alert">
            The latest publication could not be confirmed. Refresh this scope
            before drafting.
          </p>
          <button className="button secondary" onClick={props.review}>
            Refresh and review
          </button>
        </>
      );
    if (source.isPending || source.isFetching)
      return <Loading text="Loading the complete published snapshot…" />;
    if (source.isError)
      return (
        <>
          <ErrorPanel
            error={source.error}
            retry={() => void source.refetch()}
          />
          <button className="button secondary" onClick={props.leave}>
            Cancel
          </button>
        </>
      );
    if (
      source.data.version !== props.version ||
      source.data.baseline_id !== props.baseline ||
      source.data.id !== header.id ||
      source.data.tenant_id !== state.user?.tenant_id
    )
      return (
        <>
          <p role="alert">
            The snapshot does not match this publication. Refresh before
            continuing.
          </p>
          <button className="button secondary" onClick={props.review}>
            Refresh and review
          </button>
        </>
      );
  }
  if (
    device.isPending ||
    device.isFetching ||
    segment.isPending ||
    segment.isFetching
  )
    return <Loading text="Checking the exact inventory and capture scope…" />;
  if (device.isError || segment.isError)
    return (
      <>
        <ErrorPanel
          error={device.error ?? segment.error}
          retry={() => {
            void device.refetch();
            void segment.refetch();
          }}
        />
        <button className="button secondary" onClick={props.leave}>
          Cancel
        </button>
      </>
    );
  if (
    device.data.id !== props.deviceId ||
    segment.data.id !== props.segment ||
    device.data.tenant_id !== state.user?.tenant_id ||
    segment.data.tenant_id !== state.user?.tenant_id
  )
    return (
      <>
        <p role="alert">
          This scope could not be confirmed. Refresh before continuing.
        </p>
        <button className="button secondary" onClick={props.review}>
          Refresh and review
        </button>
      </>
    );
  if (device.data.archived_at !== null)
    return (
      <>
        <p role="alert">
          This inventory record is archived. New baseline publication is
          unavailable.
        </p>
        <button className="button secondary" onClick={props.review}>
          Refresh and review
        </button>
      </>
    );
  return (
    <>
      <div className="form-notice" aria-label="Publication scope">
        <strong>
          {device.data.asset_tag} · {device.data.name}
        </strong>
        <p>
          Capture segment: {segment.data.name} · {segment.data.capture_scope}
        </p>
      </div>
      <DraftForm
        {...props}
        source={props.version > 0 ? source.data : undefined}
      />
    </>
  );
}

function DraftForm({
  source,
  ...props
}: Props & {
  source?: BaselineSnapshot;
  begin: () => boolean;
  finish: () => void;
  leave: () => void;
}) {
  const { session, state } = useSession();
  const epoch = state.epoch;
  const volumeHelp = useId();
  const domainHelp = useId();
  const [draft, setDraft] = useState(() =>
    initialDraft(state.user!.id, source),
  );
  const [intent, setIntent] = useState<Publication>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const [validation, setValidation] = useState<string>();
  const mounted = useRef(false);
  const root = useRef<HTMLDivElement>(null);
  const stageHeading = useRef<HTMLHeadingElement>(null);
  const ownerPages = usePages(),
    devicePages = usePages();
  const owners = useResource("users_api_v1_users_get", {
    query: { limit: 10, after: ownerPages.after },
  });
  const devices = useResource("devices_api_v1_devices_get", {
    query: { limit: 10, after: devicePages.after, include_archived: false },
  });
  useEffect(() => {
    mounted.current = true;
    root.current?.querySelector<HTMLElement>("select,input")?.focus();
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    if (intent) stageHeading.current?.focus();
  }, [intent]);
  function field<K extends keyof BaselineDraft>(
    key: K,
    value: BaselineDraft[K],
  ) {
    setDraft((previous) => ({ ...previous, [key]: value }));
  }
  function reviewDraft(event: FormEvent) {
    event.preventDefault();
    setValidation(undefined);
    try {
      setIntent(
        buildPublication(props.deviceId, props.segment, props.version, draft),
      );
    } catch (problem) {
      setValidation(
        problem instanceof PolicyValidation
          ? problem.message
          : "The draft could not be checked.",
      );
    }
  }
  async function publish(event: FormEvent) {
    event.preventDefault();
    if (!intent || !props.begin()) return;
    setPending(true);
    setError(undefined);
    try {
      const result = await session.request(
        "publish_api_v1_devices__device_id__baseline_revisions_post",
        intent,
      );
      if (
        !checkPublicationReceipt(
          result,
          intent,
          state.user!.tenant_id,
          props.baseline,
          state.user!.id,
        )
      )
        throw new ApiFailure("invalid_response", "unknown");
      // Initial publication has no known parent ID. Bind the acknowledgement
      // back to the actual device/segment before displaying its history.
      const confirmed = await session.request(
        "current_api_v1_devices__device_id__baseline_get",
        {
          path: intent.path,
          query: intent.query,
        },
      );
      if (
        confirmed.baseline_id !== result.baseline_id ||
        confirmed.published_version < result.version
      )
        throw new ApiFailure("invalid_response", "unknown");
      if (mounted.current && session.getSnapshot().epoch === epoch)
        props.saved(result);
    } catch (problem) {
      if (mounted.current && session.getSnapshot().epoch === epoch)
        setError(problem);
    } finally {
      props.finish();
      if (mounted.current) setPending(false);
    }
  }
  const reconcile =
    error instanceof ApiFailure &&
    (error.outcome === "unknown" || error.code === "conflict");
  const retired = draft.state === "retired";
  return (
    <div ref={root}>
      {source && (
        <p className="form-notice">
          Draft source: latest published version {source.version} ·{" "}
          {source.state}. Its effective start is{" "}
          <Time value={source.effective_from} />; it may differ from the
          currently effective policy.
        </p>
      )}
      {validation && (
        <p role="alert" className="form-notice">
          {validation}
        </p>
      )}
      {!!error && <ActionError error={error} />}
      {intent ? (
        <form onSubmit={publish} aria-busy={pending}>
          <h3 ref={stageHeading} tabIndex={-1}>
            Review the complete publication
          </h3>
          <p>
            <strong>
              {intent.body.state === "retired"
                ? "Retire this scoped baseline"
                : "Publish active policy"}
            </strong>{" "}
            · next version {props.version + 1}
          </p>
          <p>{intent.body.rationale}</p>
          <dl className="record-facts">
            <div>
              <dt>Owner reference</dt>
              <dd className="break-id">{intent.body.owner_user_id}</dd>
            </div>
            <div>
              <dt>Effective start</dt>
              <dd>{intent.body.effective_from ?? "Server approval time"}</dd>
            </div>
            <div>
              <dt>Exclusive effective end</dt>
              <dd>{intent.body.effective_until ?? "No scheduled end"}</dd>
            </div>
            <div>
              <dt>Recorded connection byte limit</dt>
              <dd>
                {intent.body.connection_byte_limit === null
                  ? "Volume detection disabled"
                  : `${intent.body.connection_byte_limit} bytes`}
              </dd>
            </div>
          </dl>
          <p className="small">
            NET-004 compares the sum of origin and response bytes for each
            recorded connection. Both recorded counters are required. Equality
            does not trigger. This is an investigative signal.
          </p>
          <h4>
            Reviewed approved domains ·{" "}
            {intent.body.approved_domains?.length ?? 0}
          </h4>
          {!intent.body.approved_domains?.length && (
            <p>Explicit empty domain policy; DNS-001 does not apply.</p>
          )}
          <ul className="policy-list">
            {intent.body.approved_domains?.map((suffix) => (
              <li key={suffix}>
                <bdi className="endpoint">{suffix}</bdi>
              </li>
            ))}
          </ul>
          <h4>Reviewed peers · {intent.body.peers.length}</h4>
          {!intent.body.peers.length && <p>Explicit empty peer policy.</p>}
          <ul className="policy-list">
            {intent.body.peers.map((peer, index) => (
              <li key={index}>
                <strong className="endpoint">{peer.address}</strong>
                <span>{peer.label ?? "No configured label"}</span>
                <span className="break-id">
                  Inventory annotation: {peer.peer_device_id ?? "None"}
                </span>
              </li>
            ))}
          </ul>
          <h4>Reviewed service tuples · {intent.body.services.length}</h4>
          {!intent.body.services.length && (
            <p>Explicit empty service policy.</p>
          )}
          <ul className="policy-list">
            {intent.body.services.map((service, index) => (
              <li key={index}>
                <strong>
                  {service.peer_address ?? "Device-wide (every approved peer)"}
                </strong>
                <span>
                  {service.transport.toUpperCase()} ·{" "}
                  {service.port === null
                    ? "Protocol-only"
                    : `Port ${service.port}`}{" "}
                  · Configured service: {service.service ?? "Unspecified"}
                </span>
              </li>
            ))}
          </ul>
          <p>
            Historical approvals and alert evidence remain unchanged. A retired
            or expired approval does not restore an earlier policy.
          </p>
          <p>
            Active empty policy approves no peers or service tuples. A newer
            publication can supersede earlier scheduled changes; review the
            effective start carefully.
          </p>
          <label className="radio-choice">
            <input type="checkbox" required disabled={pending || !!error} />I
            approve this complete snapshot, scope, ownership and timing.
          </label>
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              disabled={pending}
              onClick={props.leave}
            >
              {error ? "Close and review current policy" : "Cancel"}
            </button>
            {!error && (
              <button
                type="button"
                className="button secondary"
                disabled={pending}
                onClick={() => setIntent(undefined)}
              >
                Edit draft
              </button>
            )}
            {!error && (
              <button className="button" disabled={pending}>
                {pending ? "Publishing…" : "Approve publication"}
              </button>
            )}
            {!!error && (
              <button type="button" className="button" onClick={props.review}>
                Refresh and review
              </button>
            )}
          </div>
          {reconcile && (
            <p className="small">
              This publication cannot be safely retried here. Review the current
              publication before creating another draft.
            </p>
          )}
        </form>
      ) : (
        <form onSubmit={reviewDraft}>
          <div className="baseline-fields">
            <label>
              Publication state
              <select
                value={draft.state}
                onChange={(e) =>
                  field("state", e.target.value as BaselineDraft["state"])
                }
              >
                <option value="active">Active policy</option>
                <option value="retired" disabled={props.version === 0}>
                  Retired · empty snapshot
                </option>
              </select>
            </label>
            <div>
              <label>
                Policy owner
                <select
                  value={draft.owner}
                  onChange={(e) => field("owner", e.target.value)}
                >
                  {!owners.data?.items.some(
                    (person) => person.id === draft.owner,
                  ) && (
                    <option value={draft.owner}>
                      {draft.owner === state.user?.id
                        ? "You · current administrator"
                        : "Retained owner reference · " + draft.owner}
                    </option>
                  )}
                  {owners.data?.items.map((person) => (
                    <option
                      key={person.id}
                      value={person.id}
                      disabled={!person.active}
                    >
                      {person.display_name} · {person.username}
                      {person.active ? "" : " · inactive"}
                    </option>
                  ))}
                </select>
              </label>
              {owners.isPending || owners.isFetching ? (
                <Loading text="Loading owner directory…" />
              ) : owners.isError ? (
                <ErrorPanel
                  error={owners.error}
                  retry={() => void owners.refetch()}
                />
              ) : (
                <RecordPager
                  label="Policy owners"
                  pages={ownerPages}
                  next={owners.data.next_cursor}
                />
              )}
            </div>
            <label>
              Effective start (UTC, optional)
              <input
                value={draft.start}
                onChange={(e) => field("start", e.target.value)}
                placeholder="2026-12-01T12:00:00Z"
                maxLength={40}
              />
            </label>
            <label>
              Effective end (UTC, optional)
              <input
                value={draft.end}
                onChange={(e) => field("end", e.target.value)}
                placeholder="2026-12-31T12:00:00Z"
                maxLength={40}
              />
            </label>
          </div>
          <p className="small">
            Leave start blank for server approval time. Future starts require
            UTC. End is exclusive; leave it blank for no scheduled end. The
            server rejects backdating.
          </p>
          <label>
            Recorded connection byte limit (optional)
            {/* Preserve over-range pastes so validation rejects the full value. */}
            <input
              value={draft.connectionByteLimit}
              onChange={(event) =>
                field("connectionByteLimit", event.target.value)
              }
              type="text"
              inputMode="numeric"
              maxLength={32}
              disabled={retired}
              aria-describedby={volumeHelp}
            />
          </label>
          <p id={volumeHelp} className="small">
            Origin bytes plus response bytes for one recorded connection, from 1
            through 9223372036854775807. Leave blank to disable volume
            detection. A missing counter is unavailable evidence. Retirement
            disables this limit.
          </p>
          <label>
            Approved DNS domain suffixes (optional, one per line)
            <textarea
              value={draft.domains}
              onChange={(event) => field("domains", event.target.value)}
              rows={4}
              maxLength={26000}
              disabled={retired}
              spellCheck={false}
              aria-describedby={domainHelp}
            />
          </label>
          <p id={domainHelp} className="small">
            Synthetic reserved suffixes only (.test, .example, .invalid,
            in-addr.arpa, ip6.arpa), matched on whole labels and
            case-insensitively. Used by DNS-001 only when DNS enrichment is
            enabled. Leave empty to approve none; DNS-001 then does not apply.
            Retirement clears this list.
          </p>
          <label>
            Approval rationale
            <input
              value={draft.rationale}
              onChange={(e) => field("rationale", e.target.value)}
              required
              minLength={10}
              maxLength={2000}
            />
          </label>
          <p className="small">
            10–500 readable characters. This reason is retained in immutable
            approval history.
          </p>
          {retired ? (
            <p className="form-notice">
              Retirement publishes an explicitly empty snapshot. Draft peers and
              services below will not be included.
            </p>
          ) : (
            <>
              <h3>Approved peers · {draft.peers.length} / 100</h3>
              <p>
                Explicit host IPs only. Optional inventory annotation does not
                establish hardware identity.
              </p>
              <details>
                <summary>Inventory annotation choices</summary>
                {devices.isPending || devices.isFetching ? (
                  <Loading />
                ) : devices.isError ? (
                  <ErrorPanel
                    error={devices.error}
                    retry={() => void devices.refetch()}
                  />
                ) : (
                  <>
                    <p>
                      These device choices are shared by the peer rows below.
                    </p>
                    <RecordPager
                      label="Peer inventory choices"
                      pages={devicePages}
                      next={devices.data.next_cursor}
                    />
                  </>
                )}
              </details>
              {draft.peers.map((peer, index) => (
                <fieldset className="baseline-row" key={peer.key}>
                  <legend>Peer {index + 1}</legend>
                  <label>
                    Peer IP
                    <input
                      value={peer.address}
                      onChange={(e) =>
                        field(
                          "peers",
                          draft.peers.map((p) =>
                            p.key === peer.key
                              ? { ...p, address: e.target.value }
                              : p,
                          ),
                        )
                      }
                      required
                      maxLength={45}
                    />
                  </label>
                  <label>
                    Configured peer label (optional)
                    <input
                      value={peer.label}
                      onChange={(e) =>
                        field(
                          "peers",
                          draft.peers.map((p) =>
                            p.key === peer.key
                              ? { ...p, label: e.target.value }
                              : p,
                          ),
                        )
                      }
                      maxLength={400}
                    />
                  </label>
                  <label>
                    Inventory annotation (optional)
                    <select
                      value={peer.deviceId}
                      onChange={(e) =>
                        field(
                          "peers",
                          draft.peers.map((p) =>
                            p.key === peer.key
                              ? { ...p, deviceId: e.target.value }
                              : p,
                          ),
                        )
                      }
                    >
                      <option value="">No inventory annotation</option>
                      {peer.deviceId &&
                        !devices.data?.items.some(
                          (d) => d.id === peer.deviceId,
                        ) && (
                          <option value={peer.deviceId}>
                            Retained annotation · {peer.deviceId}
                          </option>
                        )}
                      {devices.data?.items.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.asset_tag} · {d.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() =>
                      field(
                        "peers",
                        draft.peers.filter((p) => p.key !== peer.key),
                      )
                    }
                  >
                    Remove peer {index + 1}
                  </button>
                </fieldset>
              ))}
              <button
                type="button"
                className="button secondary"
                disabled={draft.peers.length >= 100}
                onClick={() =>
                  field("peers", [
                    ...draft.peers,
                    {
                      key: crypto.randomUUID(),
                      address: "",
                      label: "",
                      deviceId: "",
                    },
                  ])
                }
              >
                Add approved peer
              </button>
              <h3>Approved service tuples · {draft.services.length} / 100</h3>
              <p>
                Device-wide applies to every approved peer. Configured labels
                are approvals, not observed application telemetry.
              </p>
              {draft.services.map((service, index) => (
                <ServiceRow
                  key={service.key}
                  service={service}
                  index={index}
                  peers={draft.peers
                    .map((p) => p.address.trim())
                    .filter(Boolean)}
                  change={(value) =>
                    field(
                      "services",
                      draft.services.map((s) =>
                        s.key === service.key ? value : s,
                      ),
                    )
                  }
                  remove={() =>
                    field(
                      "services",
                      draft.services.filter((s) => s.key !== service.key),
                    )
                  }
                />
              ))}
              <button
                type="button"
                className="button secondary"
                disabled={draft.services.length >= 100}
                onClick={() =>
                  field("services", [
                    ...draft.services,
                    {
                      key: crypto.randomUUID(),
                      peerAddress: "",
                      transport: "tcp",
                      port: "",
                      service: "",
                    },
                  ])
                }
              >
                Add service tuple
              </button>
            </>
          )}
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={props.leave}
            >
              Cancel
            </button>
            <button className="button">Review publication</button>
          </div>
        </form>
      )}
    </div>
  );
}

function ServiceRow({
  service,
  index,
  peers,
  change,
  remove,
}: {
  service: ServiceDraft;
  index: number;
  peers: string[];
  change: (value: ServiceDraft) => void;
  remove: () => void;
}) {
  const port = service.transport === "tcp" || service.transport === "udp";
  return (
    <fieldset className="baseline-row">
      <legend>Service tuple {index + 1}</legend>
      <label>
        Service peer scope
        <select
          value={service.peerAddress}
          onChange={(e) => change({ ...service, peerAddress: e.target.value })}
        >
          <option value="">Device-wide · every approved peer</option>
          {service.peerAddress && !peers.includes(service.peerAddress) && (
            <option value={service.peerAddress}>
              Missing peer · {service.peerAddress}
            </option>
          )}
          {[...new Set(peers)].map((peer) => (
            <option key={peer} value={peer}>
              {peer}
            </option>
          ))}
        </select>
      </label>
      <label>
        Transport
        <select
          value={service.transport}
          onChange={(e) => {
            const transport = e.target.value as ServiceDraft["transport"];
            change({
              ...service,
              transport,
              port:
                transport === "tcp" || transport === "udp" ? service.port : "",
            });
          }}
        >
          <option value="tcp">TCP</option>
          <option value="udp">UDP</option>
          <option value="icmp">ICMP · protocol-only</option>
          <option value="unknown">Unknown · explicit protocol-only</option>
        </select>
      </label>
      <label>
        Destination port
        <input
          inputMode="numeric"
          value={service.port}
          disabled={!port}
          required={port}
          onChange={(e) => change({ ...service, port: e.target.value })}
          maxLength={5}
        />
        {!port && (
          <span className="small">
            Not applicable to this protocol-only tuple.
          </span>
        )}
      </label>
      <label>
        Configured service label (optional)
        <input
          value={service.service}
          onChange={(e) => change({ ...service, service: e.target.value })}
          maxLength={32}
        />
      </label>
      <button type="button" className="button secondary" onClick={remove}>
        Remove service tuple {index + 1}
      </button>
    </fieldset>
  );
}
