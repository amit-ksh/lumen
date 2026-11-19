"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { skipToken, useQuery } from "@tanstack/react-query";
import { Clock01Icon } from "@hugeicons/core-free-icons";
import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { Facts, Reference, type Incident } from "./investigation-common";
import { micros, owned } from "./retention-intent";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";

const holdRead =
  "investigation_hold_api_v1_incidents__incident_id__retention_hold_get";
const holdWrite =
  "change_investigation_hold_api_v1_incidents__incident_id__retention_hold_patch";
const receiptRead =
  "investigation_hold_receipt_api_v1_incidents__incident_id__retention_hold_operations__operation_id__get";
const maxVersion = 2 ** 31 - 1;
type HoldView = Outputs[typeof holdRead];
type HoldReceipt = Outputs[typeof receiptRead];
type HoldIntent = Inputs[typeof holdWrite]["body"];
type HoldAttempt = { intent: HoldIntent; receipt?: HoldReceipt };

function scoped<T extends HoldView | HoldReceipt>(
  value: T,
  tenant: string,
  item: Incident,
): T {
  owned(value, tenant);
  if (value.incident_id !== item.id || value.kind !== item.kind)
    throw new ApiFailure("invalid_response", "unknown");
  return value;
}

function checkedReceipt(
  value: HoldReceipt,
  tenant: string,
  item: Incident,
  reference: string,
  intent?: HoldIntent,
  actor?: string,
) {
  scoped(value, tenant, item);
  micros(value.changed_at);
  if (
    value.operation_id !== reference ||
    value.held !== (value.version % 2 === 1) ||
    (intent &&
      (value.actor_id !== actor ||
        value.version !== intent.expected_hold_version + 1 ||
        value.investigation_version !== intent.expected_investigation_version ||
        value.held !== intent.held))
  )
    throw new ApiFailure("invalid_response", "unknown");
  return value;
}

function checkedHold(value: HoldView, tenant: string, item: Incident) {
  scoped(value, tenant, item);
  const latest = value.latest_change;
  if (latest) checkedReceipt(latest, tenant, item, latest.operation_id);
  const closed = value.closed_at === null ? null : micros(value.closed_at);
  const basis =
    value.retention_age_basis_at === null
      ? null
      : micros(value.retention_age_basis_at);
  if (
    value.hold_version !== (latest?.version ?? 0) ||
    value.held !== (latest?.held ?? false) ||
    (latest && latest.investigation_version > value.investigation_version) ||
    (value.status === "resolved") !== (closed !== null) ||
    (closed !== null && !value.held) !== (basis !== null) ||
    (basis !== null &&
      (closed === null ||
        basis < closed ||
        (latest && basis < micros(latest.changed_at))))
  )
    throw new ApiFailure("invalid_response", "unknown");
  return value;
}

function matches(view: HoldView, intent: HoldIntent) {
  return (
    view.hold_version === intent.expected_hold_version &&
    view.investigation_version === intent.expected_investigation_version &&
    view.held !== intent.held
  );
}

export function InvestigationHold({
  item,
  stale,
  refreshInvestigation,
}: {
  item: Incident;
  stale: boolean;
  refreshInvestigation: () => void;
}) {
  const { session, state } = useSession();
  const tenant = state.user?.tenant_id ?? "";
  const actor = state.user?.id ?? "";
  const { kind, id } = item;
  const key = useMemo(
    () => [state.epoch, tenant, actor, "investigation-hold", kind, id],
    [state.epoch, tenant, actor, kind, id],
  );
  const attemptKey = useMemo(() => [...key, "attempt"], [key]);
  const args = { path: { incident_id: id }, query: { kind } };
  const [review, setReview] = useState<HoldIntent>();
  const [lookup, setLookup] = useState("");
  const [check, setCheck] = useState(0);
  const heading = useId();
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const focusReceipt = useRef(false);
  const attempt = useQuery<HoldAttempt | null>({
    queryKey: attemptKey,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  const confirmed = attempt?.receipt;
  const pending = attempt && !confirmed ? attempt.intent : undefined;
  const reference = pending?.operation_id || lookup || confirmed?.operation_id;
  const data = useQuery({
    queryKey: [...key, "current"],
    queryFn: async ({ signal }) =>
      checkedHold(await session.request(holdRead, args, signal), tenant, item),
  });
  const { refetch: refreshHold } = data;
  const current = !data.isFetching && !data.isError ? data.data : undefined;
  const receipt = useQuery({
    queryKey: [...key, "receipt", reference, check],
    queryFn:
      reference && !review && (pending || lookup)
        ? async ({ signal }) =>
            checkedReceipt(
              await session.request(
                receiptRead,
                {
                  path: { incident_id: id, operation_id: reference },
                  query: { kind },
                },
                signal,
              ),
              tenant,
              item,
              reference,
              attempt?.intent.operation_id === reference
                ? attempt.intent
                : undefined,
              actor,
            )
        : skipToken,
  });
  const recorded =
    !receipt.isFetching && !receipt.isError
      ? (receipt.data ??
        (reference === confirmed?.operation_id ? confirmed : undefined))
      : undefined;
  const missing =
    !receipt.isFetching &&
    receipt.error instanceof ApiFailure &&
    receipt.error.code === "not_found";
  const synced =
    current &&
    !stale &&
    current.investigation_version === item.version &&
    current.status === item.status &&
    (!confirmed ||
      current.hold_version > confirmed.version ||
      (current.hold_version === confirmed.version &&
        current.latest_change?.operation_id === confirmed.operation_id));
  const outdated = pending && synced && !matches(current, pending);
  const canReview = synced && !pending && current.hold_version < maxVersion;

  useEffect(() => {
    if (
      session.getSnapshot() !== state ||
      review ||
      (!recorded && !receipt.isError)
    )
      return;
    const stored = session.queries.getQueryData<HoldAttempt | null>(attemptKey);
    if (
      recorded &&
      stored &&
      !stored.receipt &&
      stored.intent.operation_id === recorded.operation_id
    ) {
      session.queries.setQueryData<HoldAttempt>(attemptKey, {
        ...stored,
        receipt: recorded,
      });
      void refreshHold();
    }
    if (focusReceipt.current) {
      resultHeading.current?.focus();
      focusReceipt.current = false;
    }
  }, [
    attemptKey,
    receipt.isError,
    recorded,
    refreshHold,
    review,
    session,
    state,
  ]);

  function lookupReceipt(value: string) {
    focusReceipt.current = true;
    setLookup(value);
    setCheck((number) => number + 1);
  }

  function reconcile() {
    if (review) lookupReceipt(review.operation_id);
    setReview(undefined);
    void refreshHold();
  }

  async function send(intent: HoldIntent) {
    if (session.getSnapshot() !== state || state.user?.role !== "admin")
      throw new ApiFailure("session_changed", "not_sent");
    const prior = session.queries.getQueryData<HoldAttempt | null>(attemptKey);
    const retry =
      prior &&
      !prior.receipt &&
      prior.intent.operation_id === intent.operation_id;
    if (
      !synced ||
      !matches(current, intent) ||
      (prior && !prior.receipt && !retry)
    )
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData<HoldAttempt>(attemptKey, { intent });
    try {
      return checkedReceipt(
        await session.request(holdWrite, { ...args, body: intent }),
        tenant,
        item,
        intent.operation_id,
        intent,
        actor,
      );
    } catch (error) {
      if (
        !retry &&
        session.getSnapshot() === state &&
        error instanceof ApiFailure &&
        error.outcome !== "unknown"
      ) {
        session.queries.setQueryData(attemptKey, prior ?? null);
      }
      throw error;
    }
  }

  return (
    <section className="panel investigation-hold" aria-labelledby={heading}>
      <div className="panel-heading">
        <div>
          <h2 id={heading}>
            <Icon icon={Clock01Icon} size={36} /> Investigation retention hold
          </h2>
          <p>
            Preserve this investigation until an administrator releases its
            hold.
          </p>
        </div>
      </div>
      {data.isPending || data.isFetching ? (
        <Loading text="Checking the investigation hold…" />
      ) : data.isError ? (
        <ErrorPanel error={data.error} retry={() => void refreshHold()} />
      ) : (
        current && (
          <>
            <span className="pill">
              {current.held
                ? "Hold active"
                : current.hold_version
                  ? "Hold released"
                  : "No hold recorded"}
            </span>
            <Facts
              values={[
                ["Hold revision", current.hold_version.toString()],
                [
                  "Human resolution time",
                  <Time key="closed" value={current.closed_at} />,
                ],
                [
                  "Retention age basis",
                  current.retention_age_basis_at ? (
                    <Time key="basis" value={current.retention_age_basis_at} />
                  ) : current.held ? (
                    "Age basis unavailable while held."
                  ) : (
                    "Age begins after resolution."
                  ),
                ],
                [
                  "Latest hold decision",
                  <Time
                    key="changed"
                    value={current.latest_change?.changed_at ?? null}
                  />,
                ],
                [
                  "Latest operation reference",
                  <Reference
                    key="latest"
                    value={current.latest_change?.operation_id ?? null}
                  />,
                ],
              ]}
            />
            {!synced && (
              <p className="form-notice" role="status">
                The hold or investigation changed. Refresh the investigation
                before reviewing its hold.
              </p>
            )}
            {current.hold_version === maxVersion && (
              <p className="small">This hold reached its revision limit.</p>
            )}
            <div className="case-actions">
              <button
                type="button"
                className="button secondary"
                onClick={refreshInvestigation}
              >
                Refresh investigation
              </button>
              <button
                type="button"
                className="button"
                disabled={!canReview}
                onClick={() =>
                  setReview({
                    operation_id: crypto.randomUUID(),
                    expected_hold_version: current.hold_version,
                    expected_investigation_version:
                      current.investigation_version,
                    held: !current.held,
                  })
                }
              >
                {current.held ? "Review release hold" : "Review place hold"}
              </button>
            </div>
          </>
        )
      )}
      {reference && !review && (
        <div>
          <h3 ref={resultHeading} tabIndex={-1}>
            Hold decision receipt
          </h3>
          <p>
            Operation reference <Reference value={reference} />
          </p>
          {receipt.isFetching ? (
            <Loading text="Checking the hold decision receipt…" />
          ) : recorded ? (
            <Facts
              values={[
                ["Decision", recorded.held ? "Placed" : "Released"],
                [
                  "Approved at",
                  <Time key="approved" value={recorded.changed_at} />,
                ],
                [
                  "Approving administrator",
                  <Reference key="actor" value={recorded.actor_id} />,
                ],
                [
                  "Reviewed investigation version",
                  recorded.investigation_version.toString(),
                ],
                ["Resulting hold revision", recorded.version.toString()],
              ]}
            />
          ) : missing ? (
            <>
              <p className="small" role="status">
                A receipt has yet to be recorded for this reference.
              </p>
              <div className="case-actions">
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => void receipt.refetch()}
                >
                  Check hold receipt again
                </button>
                {pending && synced && !outdated && (
                  <button
                    type="button"
                    className="button"
                    onClick={() => setReview(pending)}
                  >
                    Review original hold decision
                  </button>
                )}
                {pending && outdated && (
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => {
                      session.queries.setQueryData(attemptKey, null);
                      void refreshHold();
                    }}
                  >
                    Review current hold version
                  </button>
                )}
              </div>
            </>
          ) : (
            receipt.isError && (
              <ErrorPanel
                error={receipt.error}
                retry={() => void receipt.refetch()}
              />
            )
          )}
        </div>
      )}
      <form
        className="saved-filter-choice"
        onSubmit={(event) => {
          event.preventDefault();
          const value = String(
            new FormData(event.currentTarget).get("reference"),
          );
          lookupReceipt(value.toLowerCase());
        }}
      >
        <label>
          Hold operation reference
          <input
            name="reference"
            autoComplete="off"
            spellCheck={false}
            required
            minLength={36}
            maxLength={36}
            pattern="[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
          />
        </label>
        <button
          type="submit"
          className="button secondary"
          disabled={!!pending || receipt.isFetching}
        >
          Look up hold receipt
        </button>
      </form>
      {review && (
        <ConfigurationDialog
          title={
            review.held
              ? "Place investigation hold"
              : "Release investigation hold"
          }
          eyebrow="Administrator retention review"
          description={
            review.held
              ? "The investigation stays on hold until an administrator explicitly releases it."
              : "For a resolved investigation, the retention age basis begins at or after this release."
          }
          close={() => setReview(undefined)}
          reconcile={reconcile}
        >
          <HoldApproval
            item={item}
            intent={review}
            send={send}
            saved={reconcile}
          />
        </ConfigurationDialog>
      )}
    </section>
  );
}

function HoldApproval({
  item,
  intent,
  send,
  saved,
}: {
  item: Incident;
  intent: HoldIntent;
  send: (intent: HoldIntent) => Promise<HoldReceipt>;
  saved: (choice: HoldReceipt) => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, saved, intent);
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          ["Investigation", item.title],
          [
            "Reviewed investigation version",
            intent.expected_investigation_version.toString(),
          ],
          ["Expected hold revision", intent.expected_hold_version.toString()],
          [
            "Operation reference",
            <Reference key="operation" value={intent.operation_id} />,
          ],
        ]}
      />
      <ConfigurationConsent
        pending={flow.pending}
        error={flow.error}
        gate={gate}
        label={intent.held ? "Place hold" : "Release hold"}
        approvalLabel="I approve this decision for the reviewed investigation."
      />
    </form>
  );
}
