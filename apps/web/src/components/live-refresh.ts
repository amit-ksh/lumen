"use client";

import { useSyncExternalStore } from "react";

/**
 * One shared "live refresh" switch for every poller in the workspace, so the
 * Overview pause control also pauses new-alert checks. `nonce` lets a manual
 * refresh ask the watcher to read once more.
 */
type Snapshot = { live: boolean; nonce: number };
let snapshot: Snapshot = { live: true, nonce: 0 };
const listeners = new Set<() => void>();
function publish(next: Snapshot) {
  snapshot = next;
  listeners.forEach((listener) => listener());
}
export const liveRefresh = {
  setLive: (live: boolean) => publish({ ...snapshot, live }),
  requestRead: () => publish({ ...snapshot, nonce: snapshot.nonce + 1 }),
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  get: () => snapshot,
};
export function useLiveRefresh(): Snapshot {
  return useSyncExternalStore(
    liveRefresh.subscribe,
    liveRefresh.get,
    liveRefresh.get,
  );
}
