"use client";

import { HugeiconsIcon, type HugeiconsProps } from "@hugeicons/react";
import { RefreshIcon, AlertCircleIcon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { ApiFailure } from "../lib/api/client.ts";
import { browserOperations } from "../lib/api/generated/operations.ts";
import type { Inputs, OperationId, Outputs } from "../lib/api/client.ts";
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
  refetchInterval: number | false = false,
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
    queryFn: ({ signal }) => session.request(operation, args, signal),
    enabled: enabled && state.status === "ready",
    // React Query stops interval refetches while the tab is hidden.
    refetchInterval,
    refetchIntervalInBackground: false,
  });
}
/**
 * 1.5px stroke next to 400-weight text, 2px next to 500-600-weight text.
 * `absoluteStrokeWidth` keeps the drawn stroke the same at every icon size.
 */
export function Icon({
  icon,
  size = 24,
  strokeWidth = 1.5,
}: {
  icon: NonNullable<HugeiconsProps["icon"]>;
  size?: number;
  strokeWidth?: 1.5 | 2;
}) {
  return (
    <HugeiconsIcon
      icon={icon}
      size={size}
      strokeWidth={strokeWidth}
      absoluteStrokeWidth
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
/** Displays UTC to the second; the exact API value stays in `dateTime` and the title. */
const secondPrecision =
  /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?(?:Z|\+00:?00)$/;
export function Time({ value }: { value: string | null }) {
  if (!value) return <span className="muted">Not recorded</span>;
  const match = secondPrecision.exec(value);
  return (
    <time dateTime={value} title={value} className="timestamp">
      {match ? match[1] + " " + match[2] + " UTC" : value}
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
