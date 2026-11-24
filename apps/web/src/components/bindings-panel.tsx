"use client";

import { useState, type FormEvent } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";
import { IdentityConfidenceCopy, IdentityMethodBadge } from "./identity-badge";

type Binding =
  Outputs["device_bindings_api_v1_device_bindings_get"]["items"][number];
const MAC = /^02([:-][0-9a-fA-F]{2}){5}$/;

/**
 * Approved hardware-address bindings for one device (ADR-0048). Bindings are effective-dated and
 * append-only; a retirement is a new revision, never an edit. Hardware addresses are untrusted
 * text and rendered as such. Analysts read; only administrators change.
 */
export function BindingsPanel({
  deviceId,
  archived = false,
}: {
  deviceId: string;
  archived?: boolean;
}) {
  const { state } = useSession();
  const role = state.user?.role;
  const mayRead = role === "admin" || role === "analyst";
  const admin = role === "admin" && !archived;
  const bindings = useResource(
    "device_bindings_api_v1_device_bindings_get",
    { query: { device_id: deviceId, limit: 20 } },
    mayRead,
    "bindings",
  );
  const [creating, setCreating] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  if (!mayRead) return null;
  async function refreshed() {
    setCreating(false);
    await bindings.refetch();
  }
  return (
    <section className="panel" aria-labelledby="bindings-title">
      <div className="panel-heading">
        <h2 id="bindings-title">Approved hardware bindings</h2>
        {admin && (
          <button
            type="button"
            className="button secondary"
            onClick={() => setCreating(true)}
          >
            Bind a hardware address
          </button>
        )}
      </div>
      <p>
        An administrator-approved binding lets passive DHCP and ARP sightings of
        a synthetic hardware address be attributed to this device from its start
        time onward. It does not rewrite earlier observations, and the static
        mapping always takes precedence.
      </p>
      <IdentityConfidenceCopy />
      {bindings.isPending || bindings.isFetching ? (
        <Loading text="Loading hardware bindings…" />
      ) : bindings.isError ? (
        <ErrorPanel
          error={bindings.error}
          retry={() => void bindings.refetch()}
        />
      ) : !bindings.data.items.length ? (
        <p>No hardware address is bound to this device.</p>
      ) : (
        bindings.data.items.map((binding) => (
          <BindingItem
            key={binding.id + ":" + binding.version}
            binding={binding}
            admin={admin}
            changed={refreshed}
            fail={setFailure}
          />
        ))
      )}
      {creating && (
        <CreateBinding
          deviceId={deviceId}
          done={refreshed}
          cancel={() => setCreating(false)}
          fail={setFailure}
        />
      )}
      {failure !== undefined && failure instanceof ApiFailure && (
        <ActionError error={failure} />
      )}
      <Observations deviceId={deviceId} />
    </section>
  );
}

function CreateBinding({
  deviceId,
  done,
  cancel,
  fail,
}: {
  deviceId: string;
  done: () => Promise<void>;
  cancel: () => void;
  fail: (error: unknown) => void;
}) {
  const { session } = useSession();
  const segments = useResource("segments_api_v1_capture_segments_get", {
    query: { limit: 50 },
  });
  const [busy, setBusy] = useState(false);
  const [invalid, setInvalid] = useState<string>();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const mac = String(form.get("mac") ?? "").trim();
    const segment = String(form.get("segment") ?? "");
    const rationale = String(form.get("rationale") ?? "").trim();
    if (!MAC.test(mac)) {
      setInvalid("Use a synthetic hardware address beginning with 02:");
      return;
    }
    if (!segment || rationale.length < 10) {
      setInvalid("Choose a segment and give a rationale of 10 characters.");
      return;
    }
    setInvalid(undefined);
    setBusy(true);
    try {
      await session.request(
        "create_device_binding_api_v1_device_bindings_post",
        {
          body: {
            device_id: deviceId,
            capture_segment_id: segment,
            mac,
            rationale,
          },
        },
      );
      fail(undefined);
      await done();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="form-grid" onSubmit={(event) => void submit(event)}>
      <h3>Bind a hardware address</h3>
      <label>
        Capture segment
        <select name="segment" defaultValue="">
          <option value="">Choose a capture segment</option>
          {segments.data?.items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Synthetic hardware address
        <input name="mac" placeholder="02:00:5e:10:00:01" autoComplete="off" />
      </label>
      <label>
        Rationale
        <textarea name="rationale" rows={2} maxLength={500} />
      </label>
      <p className="small">
        The device must already have a static mapping on the chosen segment. The
        binding starts now and cannot be backdated.
      </p>
      {invalid && <p role="alert">{invalid}</p>}
      <div className="record-tags">
        <button className="button" disabled={busy}>
          Approve binding
        </button>
        <button type="button" className="text-button" onClick={cancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function BindingItem({
  binding,
  admin,
  changed,
  fail,
}: {
  binding: Binding;
  admin: boolean;
  changed: () => Promise<void>;
  fail: (error: unknown) => void;
}) {
  const { session } = useSession();
  const history = useResource(
    "device_binding_history_api_v1_device_bindings__binding_id__revisions_get",
    { path: { binding_id: binding.id }, query: { limit: 10 } },
    true,
    "binding-history",
  );
  const [retiring, setRetiring] = useState(false);
  const [busy, setBusy] = useState(false);
  const latest = history.data?.items.at(-1);
  async function retire(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const rationale = String(
      new FormData(event.currentTarget).get("rationale") ?? "",
    ).trim();
    if (rationale.length < 10) return;
    setBusy(true);
    try {
      await session.request(
        "publish_device_binding_api_v1_device_bindings__binding_id__revisions_post",
        {
          path: { binding_id: binding.id },
          body: { version: binding.version, state: "retired", rationale },
        },
      );
      fail(undefined);
      await changed();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="history-block">
      <h3>
        <bdi className="mono">{binding.mac}</bdi>
      </h3>
      <p className="break-id small">Segment {binding.capture_segment_id}</p>
      <p className="muted">
        Latest revision {binding.version}
        {latest ? " · " + latest.state : ""}
      </p>
      {history.isError && (
        <ErrorPanel
          error={history.error}
          retry={() => void history.refetch()}
        />
      )}
      {history.data?.items.map((revision) => (
        <article className="history-item" key={revision.id}>
          <div className="inline-facts">
            <span className="pill neutral">
              v{revision.version} · {revision.state}
            </span>
          </div>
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
            Recorded <Time value={revision.recorded_at} /> ·{" "}
            {revision.rationale}
          </p>
        </article>
      ))}
      {admin && latest?.state === "active" && (
        <>
          {!retiring ? (
            <button
              type="button"
              className="text-button"
              onClick={() => setRetiring(true)}
            >
              Retire this binding
            </button>
          ) : (
            <form onSubmit={(event) => void retire(event)}>
              <label>
                Retirement rationale
                <input name="rationale" maxLength={500} autoComplete="off" />
              </label>
              <button className="button secondary" disabled={busy}>
                Confirm retirement
              </button>
            </form>
          )}
        </>
      )}
    </div>
  );
}

function Observations({ deviceId }: { deviceId: string }) {
  const query = useResource(
    "identity_observations_api_v1_identity_observations_get",
    { query: { device_id: deviceId, limit: 5 } },
    true,
    "identity-observations",
  );
  if (query.isPending || query.isFetching) return null;
  if (query.isError || !query.data.items.length) return null;
  return (
    <>
      <h3>Recent passive observations</h3>
      <ul className="policy-list">
        {query.data.items.map((item) => (
          <li key={item.id}>
            <span>
              <Time value={item.observed_at} /> ·{" "}
              <bdi className="mono">{item.mac}</bdi> at{" "}
              <span className="endpoint">{item.ip}</span>
            </span>
            <IdentityMethodBadge
              method={item.identity_method}
              confidence={item.identity_confidence}
            />
          </li>
        ))}
      </ul>
    </>
  );
}
