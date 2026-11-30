"use client";

import "../app/toast.css";
import { useEffect, useRef, useState } from "react";
import { Cancel01Icon, Notification01Icon } from "@hugeicons/core-free-icons";
import { Icon, useResource } from "./ui";
import { useLiveRefresh } from "./live-refresh";

const INTERVAL = 60_000;

/**
 * Counts alerts not seen before on each refresh. Nothing fires on the first
 * read. `viewing` clears the count while the Alerts page is open.
 */
export function useAlertWatch(viewing: boolean) {
  const { live, nonce } = useLiveRefresh();
  const query = useResource(
    "alerts_api_v1_alerts_get",
    { query: { limit: 20 } },
    true,
    "alert-watch",
    live ? INTERVAL : false,
  );
  const seen = useRef<Set<string> | null>(null);
  const [unseen, setUnseen] = useState(0);
  const [toast, setToast] = useState<number>();
  const refetch = query.refetch;
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    void refetch();
  }, [nonce, refetch]);
  const data = query.data;
  useEffect(() => {
    if (!data) return;
    const keys = data.items.map((item) => item.kind + ":" + item.id);
    if (seen.current) {
      const added = keys.filter((key) => !seen.current!.has(key));
      if (added.length && !viewing) {
        setUnseen((count) => count + added.length);
        setToast(added.length);
      }
    }
    seen.current = new Set([...(seen.current ?? []), ...keys]);
  }, [data, viewing]);
  // Opening the Alerts page counts as seeing everything so far.
  const [wasViewing, setWasViewing] = useState(viewing);
  if (wasViewing !== viewing) {
    setWasViewing(viewing);
    if (viewing) {
      setUnseen(0);
      setToast(undefined);
    }
  }
  return { unseen, toast, dismiss: () => setToast(undefined) };
}

export function AlertToast({
  count,
  open,
  dismiss,
}: {
  count?: number;
  open: () => void;
  dismiss: () => void;
}) {
  return (
    <div className="toast-region" role="status" aria-live="polite">
      {count ? (
        <div className="toast">
          <span className="toast-icon" aria-hidden="true">
            <Icon icon={Notification01Icon} size={20} strokeWidth={2} />
          </span>
          <div>
            <strong>
              {count === 1 ? "1 new alert" : count + " new alerts"}
            </strong>
            <p>Investigative signals for review. Not confirmed compromise.</p>
          </div>
          <button type="button" className="button secondary" onClick={open}>
            View alerts
          </button>
          <button
            type="button"
            className="icon-button toast-close"
            aria-label="Dismiss notification"
            onClick={dismiss}
          >
            <Icon icon={Cancel01Icon} size={18} strokeWidth={2} />
          </button>
        </div>
      ) : null}
    </div>
  );
}
