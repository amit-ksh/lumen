"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
} from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { SessionController } from "../lib/session.ts";

const SessionContext = createContext<SessionController | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session] = useState(() => new SessionController());
  useEffect(() => {
    let active = true;
    const remote = new Map<string, ReturnType<typeof setTimeout>>();
    const channel =
      typeof BroadcastChannel === "undefined"
        ? undefined
        : new BroadcastChannel("lumen-session");
    const mayRestore = () => active && !document.hidden && !remote.size;
    session.setRestoreGuard(mayRestore);
    const refresh = () => {
      if (mayRestore()) void session.refresh().catch(() => undefined);
    };
    let pendingCheck: ReturnType<typeof setTimeout> | undefined;
    // Recheck pending visibility when a foreground notification was lost.
    const watchChecking = () => {
      clearTimeout(pendingCheck);
      if (!active || session.getSnapshot().status !== "checking") return;
      pendingCheck = setTimeout(() => {
        if (session.getSnapshot().status === "checking") refresh();
        watchChecking();
      }, 1_000);
    };
    const hide = () => session.suspend();
    // Focus returns without the page ever being hidden (browser chrome, a dialog, another
    // window), or a tab becomes visible again: verify in place so the open workspace and
    // any draft survive an unchanged identity. A changed or failed check still clears.
    const revalidate = () => {
      if (mayRestore()) void session.revalidate().catch(() => undefined);
    };
    // A signed-out page holds no workspace data, and other tabs announce sign-in over the
    // channel, so focus and tab switches leave it (and a half-typed sign-in) alone.
    const signedOut = () => session.getSnapshot().status === "anonymous";
    const returned = () => {
      if (!signedOut()) revalidate();
    };
    const visibility = () => {
      // A ready workspace stays mounted while the tab is in the background (drafts,
      // filters and scroll position survive a tab switch); so does the signed-out landing.
      // Any other state is hidden as before and restored when visible.
      if (document.hidden) {
        const status = session.getSnapshot().status;
        if (status !== "ready" && status !== "anonymous") hide();
      } else returned();
    };
    // A cleared visible session must settle even if a lifecycle resume signal
    // was missed. The controller coalesces checks and failures are terminal.
    const unsubscribe = session.subscribe(() => {
      if (session.getSnapshot().status === "checking") queueMicrotask(refresh);
      watchChecking();
    });
    session.setNotifier((phase, id) => {
      try {
        channel?.postMessage({ phase, id });
      } catch {
        /* Closing tab: no credentials or state are sent. */
      }
    });
    if (channel)
      channel.onmessage = (event: MessageEvent<unknown>) => {
        const data = event.data as { phase?: unknown; id?: unknown } | null;
        if (
          !data ||
          typeof data.id !== "string" ||
          !/^[a-f0-9-]{36}$/.test(data.id)
        )
          return;
        if (data.phase === "begin") {
          session.suspend();
          if (remote.has(data.id)) return;
          const id = data.id;
          remote.set(
            id,
            setTimeout(() => {
              remote.delete(id);
              session.verificationFailed();
            }, 15_000),
          );
        } else if (data.phase === "settled") {
          clearTimeout(remote.get(data.id));
          remote.delete(data.id);
          session.suspend();
          refresh();
        }
      };
    // Delay first restore one microtask so React's development effect rehearsal does not abort it.
    queueMicrotask(refresh);
    watchChecking();
    window.addEventListener("focus", returned);
    window.addEventListener("online", revalidate);
    window.addEventListener("pageshow", revalidate);
    window.addEventListener("pagehide", hide);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      active = false;
      clearTimeout(pendingCheck);
      unsubscribe();
      channel?.close();
      for (const timer of remote.values()) clearTimeout(timer);
      window.removeEventListener("focus", returned);
      window.removeEventListener("online", revalidate);
      window.removeEventListener("pageshow", revalidate);
      window.removeEventListener("pagehide", hide);
      document.removeEventListener("visibilitychange", visibility);
      // Hide stale state; a visible remount verifies current authority again.
      session.suspend();
    };
  }, [session]);
  return (
    <SessionContext.Provider value={session}>
      <QueryClientProvider client={session.queries}>
        {children}
      </QueryClientProvider>
    </SessionContext.Provider>
  );
}

export function useSession() {
  const session = useContext(SessionContext);
  if (!session) throw new Error("Session provider is required");
  const state = useSyncExternalStore(
    session.subscribe,
    session.getSnapshot,
    session.getServerSnapshot,
  );
  return { session, state };
}
