"use client";

import { HugeiconsIcon, type HugeiconsProps } from "@hugeicons/react";
import { RefreshIcon, AlertCircleIcon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { ApiFailure } from "../lib/api/client.ts";
import { browserOperations } from "../lib/api/generated/operations.ts";
import type { Inputs, OperationId, Outputs } from "../lib/api/client.ts";
import type { SessionState } from "../lib/session.ts";
import {
  checkedDeviceDetail,
  checkedDevicePage,
  type DeviceListQuery,
} from "./device-read";
import { useSession } from "./session-provider";

type ReadOperation = {
  [K in OperationId]: (typeof browserOperations)[K]["method"] extends "GET"
    ? K
    : never;
}[OperationId];
export function useResource<K extends ReadOperation>(
  operation: K,
  args: Inputs[NoInfer<K>],
  enabled = true,
  readScope = "shared",
  check?: (value: Outputs[K], user: SessionState["user"]) => Outputs[K],
) {
  const { session, state } = useSession();
  return useQuery<Outputs[K], ApiFailure>({
    queryKey: [
      state.epoch,
      state.user?.tenant_id,
      state.user?.id,
      operation,
      args,
      readScope,
    ],
    queryFn: async ({ signal }) => {
      const value = await session.request(operation, args, signal);
      return check ? check(value, state.user) : value;
    },
    enabled: enabled && state.status === "ready",
  });
}
export function useDeviceRead(id: string, readScope = "shared") {
  return useResource(
    "device_detail_api_v1_devices__device_id__get",
    { path: { device_id: id } },
    !!id,
    readScope,
    (value, user) => checkedDeviceDetail(value, user, id),
  );
}

export function useDevicePage(query: DeviceListQuery) {
  return useResource(
    "devices_api_v1_devices_get",
    { query },
    true,
    "shared",
    (value, user) => checkedDevicePage(value, user, query),
  );
}

export function Icon({
  icon,
  size = 24,
}: {
  icon: NonNullable<HugeiconsProps["icon"]>;
  size?: number;
}) {
  return (
    <HugeiconsIcon
      icon={icon}
      size={size}
      strokeWidth={1.7}
      aria-hidden="true"
    />
  );
}
export function Loading({
  text = "Loading approved information…",
}: {
  text?: string;
}) {
  return (
    <div className="state-panel" role="status">
      <span className="loading-dot" />
      {text}
    </div>
  );
}
export function ErrorPanel({
  error,
  retry,
}: {
  error?: unknown;
  retry: () => void;
}) {
  return (
    <div className="state-panel error-panel" role="alert">
      <Icon icon={AlertCircleIcon} />
      <div>
        <strong>Information is unavailable</strong>
        <p>
          {error instanceof ApiFailure
            ? error.message
            : "The information could not be verified. Try refreshing."}
        </p>
        <button className="button secondary" onClick={retry}>
          <Icon icon={RefreshIcon} size={18} />
          Try again
        </button>
      </div>
    </div>
  );
}
export function ActionError({ error }: { error: unknown }) {
  if (!error) return null;
  const uncertain = error instanceof ApiFailure && error.outcome === "unknown";
  return (
    <div className="action-error" role="alert">
      <strong>
        {uncertain
          ? "The response was not confirmed."
          : "The change was not accepted."}
      </strong>
      <p>
        {uncertain
          ? "This change may have been saved. Refresh the record before another attempt."
          : error instanceof ApiFailure
            ? error.message
            : "Refresh the information before trying again."}
      </p>
    </div>
  );
}
export function Time({ value }: { value: string | null }) {
  if (!value) return <span className="muted">Not recorded</span>;
  return (
    <time dateTime={value} className="timestamp">
      {value.replace("T", " ").replace(/(?:\.0+)?(?:Z|\+00:00)$/, " UTC")}
    </time>
  );
}
export function PageHeading({
  eyebrow,
  title,
  children,
  actions,
}: {
  eyebrow: string;
  title: string;
  children: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1 tabIndex={-1}>{title}</h1>
        <p>{children}</p>
      </div>
      <div className="heading-actions">{actions}</div>
    </header>
  );
}
export function Pagination({
  label = "Result pages",
  hasNext,
  hasPrevious,
  next,
  previous,
}: {
  label?: string;
  hasNext: boolean;
  hasPrevious: boolean;
  next: () => void;
  previous: () => void;
}) {
  return (
    <nav className="pagination" aria-label={label}>
      <button
        className="button secondary"
        disabled={!hasPrevious}
        onClick={previous}
      >
        Previous page
      </button>
      <button className="button secondary" disabled={!hasNext} onClick={next}>
        Next page
      </button>
    </nav>
  );
}
export const profileLabels = {
  patient_monitor: "Patient monitor",
  infusion_pump: "Infusion pump",
  ventilator: "Ventilator",
  other: "Other",
};
