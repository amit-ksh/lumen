"use client";

import { useState, type FormEvent } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client";
import { signalEvidenceRead } from "./retention-intent";
import { useRetentionRead } from "./retention-query";
import { ErrorPanel, Loading, Time } from "./ui";

const uuid =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

type Review = Outputs[typeof signalEvidenceRead];

const timing: Record<Review["timing"]["status"], string> = {
  no_positive_evidence: "No positive evidence is linked",
  policy_disabled: "The period for this signal family is disabled",
  held: "A retention hold protects this case",
  investigation_pending:
    "The case needs retirement or has attached manual work",
  source_work_incomplete: "Required work is incomplete",
  age_not_reached: "The retention period has not elapsed",
  age_reached: "Eligible for administrator review",
};

function checked(value: Review, tenant: string, incident: string): Review {
  if (value.tenant_id !== tenant || value.signal_incident_id !== incident)
    throw new ApiFailure("invalid_response", "unknown");
  return value;
}

function Result({ incident }: { incident: string }) {
  const result = useRetentionRead(
    signalEvidenceRead,
    { path: { incident_id: incident } },
    (view, tenant) => checked(view, tenant, incident),
    true,
    "signal-evidence-review",
  );
  if (result.isPending || result.isFetching)
    return <Loading text="Checking the signal evidence…" />;
  if (result.isError)
    return (
      <ErrorPanel error={result.error} retry={() => void result.refetch()} />
    );
  const view = result.data;
  return (
    <dl className="facts" aria-label="Signal evidence eligibility">
      <div>
        <dt>Status</dt>
        <dd>{timing[view.timing.status]}</dd>
      </div>
      <div>
        <dt>Signal family</dt>
        <dd>{view.family === "dns" ? "DNS" : "Passive identity"}</dd>
      </div>
      <div>
        <dt>Alerts and observations</dt>
        <dd>
          {view.alert_count} alerts, {view.observation_count} observations
        </dd>
      </div>
      <div>
        <dt>Open dependencies</dt>
        <dd>
          {view.unretired_count} unretired, {view.attached_manual_count} manual
          cases, {view.held_signal_count + view.held_manual_count} holds
        </dd>
      </div>
      {view.timing.eligible_at && (
        <div>
          <dt>Eligible from</dt>
          <dd>
            <Time value={view.timing.eligible_at} />
          </dd>
        </div>
      )}
    </dl>
  );
}

export function SignalEvidenceLookup() {
  const [incident, setIncident] = useState<string>();
  function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get("incident"));
    setIncident(value.toLowerCase());
  }
  return (
    <details>
      <summary>Review a signal case for evidence expiry</summary>
      <p>
        Positive observations are removed only after the case is retired, no
        hold applies and the family period has passed. Each expiry needs a
        separate approval and a separate removal authorization.
      </p>
      <form onSubmit={lookup} onChange={() => setIncident(undefined)}>
        <label>
          Signal investigation reference
          <input required name="incident" pattern={uuid} maxLength={36} />
        </label>
        <button className="button secondary">Review eligibility</button>
      </form>
      {incident && <Result incident={incident} />}
    </details>
  );
}
