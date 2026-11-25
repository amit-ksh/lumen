"use client";

import { useEffect, useRef, useState } from "react";
import { useSession } from "./session-provider";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import {
  buildSegmentIntent,
  sendSegmentIntent,
  type Segment,
  type SegmentIntent,
} from "./identity-draft.ts";

type Props = {
  close: () => void;
  reconcile: () => void;
  saved: (segment: Segment) => void;
};
export function SegmentEditor(props: Props) {
  return (
    <ConfigurationDialog
      title="Create capture segment"
      close={props.close}
      reconcile={props.reconcile}
    >
      <SegmentForm saved={props.saved} />
    </ConfigurationDialog>
  );
}
function SegmentForm({ saved }: { saved: (segment: Segment) => void }) {
  const gate = useConfigurationGate();
  const { session } = useSession();
  const [slug, setSlug] = useState(""),
    [name, setName] = useState(""),
    [scope, setScope] = useState("");
  const form = useRef<HTMLFormElement>(null);
  const flow = useConfigurationFlow(
    gate,
    (intent: SegmentIntent) => sendSegmentIntent(session, intent),
    saved,
  );
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (flow.intent) reviewHeading.current?.focus();
    else form.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [flow.intent]);
  useEffect(() => {
    form.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, []);
  return (
    <>
      <p>
        This creates lab scope documentation. It does not start packet capture
        or verify traffic visibility.
      </p>
      {flow.validation && (
        <p className="form-notice" role="alert">
          {flow.validation}
        </p>
      )}
      {flow.intent ? (
        <form onSubmit={flow.publish} aria-busy={flow.pending}>
          <h3 ref={reviewHeading} tabIndex={-1}>
            Review capture segment
          </h3>
          <dl className="record-facts">
            <div>
              <dt>Segment name</dt>
              <dd>{flow.intent.body.name}</dd>
            </div>
            <div>
              <dt>Stable slug</dt>
              <dd>{flow.intent.body.slug}</dd>
            </div>
            <div>
              <dt>Declared capture scope</dt>
              <dd>{flow.intent.body.capture_scope}</dd>
            </div>
          </dl>
          <p>
            The slug is permanent. The name, description and scope can be edited
            later by an administrator; every edit is kept in revision history.
          </p>
          <ConfigurationConsent
            pending={flow.pending}
            error={flow.error}
            label="Approve capture segment"
            edit={flow.edit}
            gate={gate}
          />
        </form>
      ) : (
        <form
          ref={form}
          onSubmit={(event) =>
            flow.prepare(event, () => buildSegmentIntent(slug, name, scope))
          }
        >
          <div className="baseline-fields">
            <label>
              Capture segment slug
              <input
                value={slug}
                onChange={(event) => setSlug(event.target.value)}
                required
                minLength={2}
                maxLength={63}
                pattern="[a-z][a-z0-9-]*"
              />
            </label>
            <label>
              Capture segment name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
                maxLength={400}
              />
            </label>
          </div>
          <p className="small">
            Use a lowercase stable slug with letters, digits and hyphens. The
            readable name permits up to 100 characters.
          </p>
          <label>
            Declared synthetic capture scope
            <textarea
              value={scope}
              onChange={(event) => setScope(event.target.value)}
              required
              minLength={10}
              maxLength={2000}
              rows={4}
            />
          </label>
          <p className="small">
            10–500 readable characters in one paragraph. Describe the fictional
            lab boundary; coverage remains unverified.
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={gate.leave}
            >
              Cancel
            </button>
            <button className="button">Review capture segment</button>
          </div>
        </form>
      )}
    </>
  );
}
