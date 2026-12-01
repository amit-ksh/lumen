"use client";

import { HugeiconsIcon, type HugeiconsProps } from "@hugeicons/react";
import { RefreshIcon, AlertCircleIcon } from "@hugeicons/core-free-icons";
import { useEffect } from "react";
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
  refetchInterval: number | false = false,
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
    // React Query stops interval refetches while the tab is hidden.
    refetchInterval,
    refetchIntervalInBackground: false,
  });
}
export function useDeviceRead(id: string, readScope = "shared") {
  return useResource(
    "device_detail_api_v1_devices__device_id__get",
    { path: { device_id: id } },
    !!id,
    readScope,
    false,
    (value, user) => checkedDeviceDetail(value, user, id),
  );
}

export function useDevicePage(query: DeviceListQuery) {
  return useResource(
    "devices_api_v1_devices_get",
    { query },
    true,
    "shared",
    false,
    (value, user) => checkedDevicePage(value, user, query),
  );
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
    <>
      <div className="state-panel" role="status">
        <span className="loading-dot" />
        {text}
      </div>
      <div className="skeleton-lines page" aria-hidden="true">
        <span className="skeleton skeleton-line" />
        <span className="skeleton skeleton-line" />
        <span className="skeleton skeleton-line" />
      </div>
    </>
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
/** Icon, one plain sentence and the next useful step. Never implies safety. */
export function EmptyState({
  icon,
  title,
  children,
  action,
}: {
  icon: NonNullable<HugeiconsProps["icon"]>;
  title: string;
  children: React.ReactNode;
  action?: { label: string; run: () => void };
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon" aria-hidden="true">
        <Icon icon={icon} size={28} />
      </span>
      <div>
        <strong>{title}</strong>
        <p>{children}</p>
        {action && (
          <button
            type="button"
            className="button secondary"
            onClick={action.run}
          >
            {action.label}
          </button>
        )}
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
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
/** "2026-12-01" -> "1 Dec 2026"; fixed English months so server and client render alike. */
export function readableDate(isoDate: string) {
  const [year, month, day] = isoDate.split("-");
  return `${Number(day)} ${MONTHS[Number(month) - 1]} ${year}`;
}
export function Time({ value }: { value: string | null }) {
  if (!value) return <span className="muted">Not recorded</span>;
  const match = secondPrecision.exec(value);
  return (
    <time dateTime={value} title={value} className="timestamp">
      {match ? readableDate(match[1]) + ", " + match[2] + " UTC" : value}
    </time>
  );
}
export function PageHeading({
  title,
  children,
  actions,
}: {
  /** Kept for callers; the clean shell shows the title and one short line only. */
  eyebrow?: string;
  title: string;
  children: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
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
const tabbable =
  'a[href], button:not(:disabled), input:not(:disabled):not([type="hidden"]), select:not(:disabled), textarea:not(:disabled), summary, [tabindex]:not([tabindex="-1"])';
/**
 * Keeps Tab and Shift+Tab inside the open modal dialog. Without it focus
 * leaves the page, and the window focus event re-verifies the session and
 * remounts the workspace, discarding a typed draft. Escape is handled by each
 * dialog's own `cancel` handler, which also restores focus to the opener.
 */
export function useModalFocusTrap() {
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Tab" || event.defaultPrevented) return;
      const dialogs =
        document.querySelectorAll<HTMLDialogElement>("dialog[open]");
      const dialog = dialogs[dialogs.length - 1];
      if (!dialog) return;
      const items = Array.from(
        dialog.querySelectorAll<HTMLElement>(tabbable),
      ).filter(
        (item) =>
          item.getClientRects().length > 0 &&
          !item.closest("[inert], [hidden]"),
      );
      if (items.length === 0) {
        event.preventDefault();
        return;
      }
      const first = items[0]!,
        last = items[items.length - 1]!,
        active = document.activeElement;
      if (!dialog.contains(active) || active === dialog) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      } else if (
        event.shiftKey &&
        (active === first || !items.includes(active as HTMLElement))
      ) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
}
