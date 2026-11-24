"use client";

import { skipToken, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiFailure } from "../lib/api/client";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import { checkedDeviceDetail, type DeviceRead } from "./device-read";
import {
  checkedDeviceErasureReceipt,
  checkedRetainedDevice,
  deviceDetailRead,
  deviceErasureReceiptRead,
  devicePageRead,
  sendDeviceErasure,
  type ArchivedDeviceHeader,
  type DeviceErasureAttempt,
  type DeviceErasureIntent,
  type DeviceErasureReceipt,
  type RetainedDevice,
} from "./device-erasure-intent";
import type { IdentityErasurePlan } from "./identity-erasure-intent";
import type { IdentityReceipt } from "./identity-retention-intent";
import { Facts, Reference } from "./investigation-common";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, Time } from "./ui";

function useAttempt(deviceId: string) {
  const { session, state } = useSession();
  const key = useMemo(
    () => [
      state.epoch,
      state.user?.tenant_id,
      state.user?.id,
      "device-erasure-attempt",
      deviceId,
    ],
    [state.epoch, state.user?.tenant_id, state.user?.id, deviceId],
  );
  const attempt = useQuery<DeviceErasureAttempt | null>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  }).data;
  return { session, state, key, attempt };
}

function inventoryQueries(scope: readonly unknown[], deviceId: string) {
  return ({ queryKey }: { queryKey: readonly unknown[] }) => {
    if (
      queryKey[0] !== scope[0] ||
      queryKey[1] !== scope[1] ||
      queryKey[2] !== scope[2]
    )
      return false;
    const devicePath = (
      queryKey[4] as { path?: { device_id?: string } } | undefined
    )?.path;
    const identityPath = (
      queryKey[5] as
        { path?: { kind?: string; identity_id?: string } } | undefined
    )?.path;
    return (
      queryKey[3] === devicePageRead ||
      (queryKey[3] === deviceDetailRead &&
        devicePath?.device_id === deviceId) ||
      (queryKey[3] === "identity-retention-review" &&
        identityPath?.kind === "device" &&
        identityPath.identity_id === deviceId)
    );
  };
}

export function useDeviceErasureEvidence(
  deviceId: string,
  observed: DeviceRead | undefined,
  refreshDevice: () => Promise<{ isSuccess: boolean; data?: DeviceRead }>,
) {
  const { session, state, key, attempt } = useAttempt(deviceId);
  const reconciling = attempt?.phase === "verify";
  const intent =
    attempt && attempt.phase !== "sending" ? attempt.intent : undefined;
  const discovered = observed && "state" in observed ? observed : undefined;
  const reference = intent?.operationId ?? discovered?.erasure_id ?? "";
  const query = useQuery<
    { receipt: DeviceErasureReceipt; header: RetainedDevice },
    ApiFailure
  >({
    queryKey: [
      state.epoch,
      state.user?.tenant_id,
      state.user?.id,
      "device-erasure-evidence",
      deviceId,
      reference,
    ],
    enabled:
      !!reference && state.status === "ready" && state.user?.role === "admin",
    retry: false,
    queryFn: async ({ signal }) => {
      const actor = state.user;
      if (state.status !== "ready" || actor?.role !== "admin")
        throw new ApiFailure("forbidden", "not_sent");
      const receipt = checkedDeviceErasureReceipt(
        await session.request(
          deviceErasureReceiptRead,
          { path: { operation_id: reference } },
          signal,
        ),
        actor.tenant_id,
        deviceId,
        reference,
        intent,
      );
      const rawHeader = await session
        .request(deviceDetailRead, { path: { device_id: deviceId } }, signal)
        .catch((error: unknown) => {
          // A missing header after a present receipt is inconsistent evidence.
          if (error instanceof ApiFailure && error.code === "not_found")
            throw new ApiFailure("invalid_response", "unknown");
          throw error;
        });
      const header = checkedDeviceDetail(rawHeader, actor, deviceId);
      return {
        receipt,
        header: checkedRetainedDevice(
          header,
          receipt,
          intent?.header ?? discovered,
        ),
      };
    },
  });
  const verified =
    query.isSuccess && !query.isFetching ? query.data : undefined;

  useEffect(() => {
    if (!reconciling || !intent || !verified || session.getSnapshot() !== state)
      return;
    const sameSession = (key: readonly unknown[]) =>
      key[0] === state.epoch &&
      key[1] === state.user?.tenant_id &&
      key[2] === state.user?.id;
    const sameDevice = (key: readonly unknown[]) =>
      (key[4] as { path?: { device_id?: string } } | undefined)?.path
        ?.device_id === deviceId;
    session.queries.setQueriesData<DeviceRead>(
      {
        predicate: ({ queryKey }) =>
          sameSession(queryKey) &&
          queryKey[3] === deviceDetailRead &&
          sameDevice(queryKey),
      },
      verified.header,
    );
    void session.queries.invalidateQueries({
      predicate: inventoryQueries(key, deviceId),
    });
    session.queries.setQueryData<DeviceErasureAttempt>(key, {
      intent,
      phase: "verified",
    });
  }, [deviceId, intent, key, reconciling, session, state, verified]);

  async function reviewCurrent() {
    if (
      !reconciling ||
      query.error?.code !== "not_found" ||
      !intent ||
      session.getSnapshot() !== state
    )
      return;
    const current = await refreshDevice();
    const pending = session.queries.getQueryData<DeviceErasureAttempt>(key);
    if (
      !current.isSuccess ||
      session.getSnapshot() !== state ||
      pending?.phase !== "verify" ||
      pending.intent.operationId !== intent.operationId
    )
      return;
    const header = current.data;
    if (
      header &&
      "state" in header &&
      header.erasure_id === intent.operationId
    ) {
      await query.refetch();
      return;
    }
    session.queries.setQueryData(key, null);
  }

  return { reference, query, verified, reconciling, reviewCurrent };
}

export function DeviceErasureResult({
  evidence,
}: {
  evidence: ReturnType<typeof useDeviceErasureEvidence>;
}) {
  const { state } = useSession();
  const { reference, query, verified, reconciling, reviewCurrent } = evidence;
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (reconciling && (verified || query.isError)) panel.current?.focus();
  }, [reconciling, verified, query.isError]);
  if (!reference || state.user?.role !== "admin") return null;
  const receipt = verified?.receipt;
  return (
    <section
      className="panel"
      role="region"
      aria-label="Device removal receipt"
      ref={panel}
      tabIndex={-1}
    >
      {query.isPending || query.isFetching ? (
        <Loading text="Checking the exact device removal receipt and retained header…" />
      ) : query.isError ? (
        <>
          <Facts
            values={[
              [
                "Removal operation ID",
                <Reference key="operation" value={reference} />,
              ],
            ]}
          />
          <ErrorPanel error={query.error} retry={() => void query.refetch()} />
          {reconciling && query.error.code === "not_found" && (
            <button
              className="button secondary"
              type="button"
              onClick={() => void reviewCurrent()}
            >
              Review current removal plan
            </button>
          )}
        </>
      ) : (
        receipt && (
          <>
            <p role="status">Device content removal recorded.</p>
            <Facts
              values={[
                [
                  "Removal operation ID",
                  <Reference key="operation" value={receipt.id} />,
                ],
                [
                  "Approval operation ID",
                  <Reference key="approval" value={receipt.approval_id} />,
                ],
                [
                  "Plan fingerprint",
                  <Reference key="plan" value={receipt.plan_sha256} />,
                ],
                [
                  "Recorded by",
                  <Reference key="actor" value={receipt.actor_id} />,
                ],
                [
                  "Recorded at",
                  <Time key="removed" value={receipt.erased_at} />,
                ],
                [
                  "Original archive time",
                  <Time key="archive" value={receipt.archived_at} />,
                ],
                ["Retained record version", receipt.device_version],
              ]}
            />
          </>
        )
      )}
    </section>
  );
}

function DeviceErasureConsent({
  intent,
  send,
  close,
}: {
  intent: DeviceErasureIntent;
  send: (intent: DeviceErasureIntent) => Promise<DeviceErasureReceipt>;
  close: () => void;
}) {
  const gate = useConfigurationGate();
  const flow = useConfigurationFlow(gate, send, close, intent);
  return (
    <form className="hold-approval" onSubmit={flow.publish}>
      <Facts
        values={[
          [
            "Device reference",
            <Reference key="device" value={intent.header.id} />,
          ],
          [
            "Removal operation ID",
            <Reference key="operation" value={intent.operationId} />,
          ],
          [
            "Plan fingerprint",
            <Reference key="plan" value={intent.plan.plan_sha256} />,
          ],
        ]}
      />
      <ConfigurationConsent
        gate={gate}
        pending={flow.pending}
        error={flow.error}
        label="Remove device content"
        approvalLabel="I confirm removal of the five reviewed device fields."
      />
    </form>
  );
}

export function DeviceErasureControl({
  header,
  approval,
  plan,
  refresh,
}: {
  header: ArchivedDeviceHeader;
  approval: IdentityReceipt;
  plan: IdentityErasurePlan | undefined;
  refresh: () => void;
}) {
  const { session, state, key, attempt } = useAttempt(header.id);
  const [dialog, setDialog] = useState<DeviceErasureIntent>();

  const actor = state.user?.role === "admin" ? state.user.id : undefined;

  function verifyOperation(intent: DeviceErasureIntent) {
    session.queries.setQueryData<DeviceErasureAttempt>(key, {
      intent,
      phase: "verify",
    });
    // Refresh even if the operator leaves this device before receipt verification.
    void session.queries.invalidateQueries({
      predicate: inventoryQueries(key, header.id),
    });
  }

  async function send(intent: DeviceErasureIntent) {
    if (session.getSnapshot() !== state || session.queries.getQueryData(key))
      throw new ApiFailure("conflict", "not_sent");
    session.queries.setQueryData<DeviceErasureAttempt>(key, {
      intent,
      phase: "sending",
    });
    try {
      const receipt = await sendDeviceErasure(session, intent, plan);
      if (session.getSnapshot() === state) verifyOperation(intent);
      return receipt;
    } catch (error) {
      if (session.getSnapshot() === state) {
        if (error instanceof ApiFailure && error.outcome !== "unknown") {
          session.queries.setQueryData(key, null);
          if (error.code === "conflict")
            void session.queries.invalidateQueries({
              predicate: inventoryQueries(key, header.id),
            });
        } else verifyOperation(intent);
      }
      throw error;
    }
  }

  return (
    <>
      {plan?.execution_available && !attempt && actor && (
        <button
          type="button"
          className="button secondary"
          onClick={() =>
            setDialog({
              operationId: crypto.randomUUID(),
              actor,
              approvedAt: approval.approved_at,
              plan,
              header,
            })
          }
        >
          Review device removal
        </button>
      )}
      {dialog && (
        <ConfigurationDialog
          title="Remove archived device content"
          focusTitle
          description="This permanently clears the asset tag, name, profile, description and archive rationale from the inventory record. The device reference, original clocks and historical links remain available."
          close={() => setDialog(undefined)}
          reconcile={() => {
            setDialog(undefined);
            refresh();
          }}
        >
          <DeviceErasureConsent
            intent={dialog}
            send={send}
            close={() => setDialog(undefined)}
          />
        </ConfigurationDialog>
      )}
    </>
  );
}
