"use client";

import { QueryClient } from "@tanstack/react-query";
import { ApiFailure, BrowserApi } from "./api/client.ts";
import type { Inputs, OperationId, Outputs } from "./api/client.ts";
import type { components } from "./api/generated/schema.d.ts";

type User = components["schemas"]["UserView"];
export type SessionState = {
  status: "checking" | "anonymous" | "ready" | "unavailable" | "suspended";
  epoch: number;
  user?: User;
  expiresAt?: string;
  message?: string;
};
export const SERVER_SESSION: SessionState = { status: "checking", epoch: 0 };

export class SessionController {
  readonly queries = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        staleTime: 0,
        gcTime: 0,
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
      },
      mutations: { retry: false, gcTime: 0 },
    },
  });
  readonly #api: BrowserApi;
  #state: SessionState = SERVER_SESSION;
  #listeners = new Set<() => void>();
  #auth: Promise<void> | undefined;
  #expiry: ReturnType<typeof setTimeout> | undefined;
  #notify: (phase: "begin" | "settled", id: string) => void = () => undefined;
  #closed = false;
  #mayRestore: () => boolean = () => true;

  constructor(api = new BrowserApi()) {
    this.#api = api;
  }
  getSnapshot = () => this.#state;
  getServerSnapshot = () => SERVER_SESSION;
  subscribe = (listener: () => void) => {
    this.#listeners.add(listener);
    return () => {
      this.#listeners.delete(listener);
    };
  };
  setNotifier(notify: (phase: "begin" | "settled", id: string) => void) {
    this.#notify = notify;
  }
  setRestoreGuard(allowed: () => boolean) {
    this.#mayRestore = allowed;
  }

  #set(state: SessionState) {
    this.#state = state;
    for (const listener of this.#listeners) listener();
  }
  #clear(status: SessionState["status"] = "checking", message?: string) {
    clearTimeout(this.#expiry);
    this.#api.forgetSession();
    this.queries.clear();
    this.#set({ status, epoch: this.#state.epoch + 1, message });
  }
  suspend = () => {
    if (!this.#closed) this.#clear();
  };
  verificationFailed = () => {
    if (!this.#closed)
      this.#clear(
        "unavailable",
        "A session change could not be verified. Check the session before continuing.",
      );
  };
  destroy = () => {
    this.#clear();
    this.#closed = true;
    this.#listeners.clear();
  };

  async #authenticate(
    operation:
      | "me_api_v1_auth_me_get"
      | "login_route_api_v1_auth_login_post"
      | "logout_route_api_v1_auth_logout_post",
    args: Inputs[typeof operation],
    broadcast: boolean,
  ): Promise<void> {
    if (this.#closed || this.#auth)
      throw new ApiFailure("session_busy", "not_sent");
    // Logout must retain its current CSRF until BrowserApi captures it at request start.
    clearTimeout(this.#expiry);
    this.queries.clear();
    this.#set({ status: "checking", epoch: this.#state.epoch + 1 });
    const epoch = this.#state.epoch;
    const notification = broadcast ? crypto.randomUUID() : "";
    if (broadcast) this.#notify("begin", notification);
    const work = async () => {
      try {
        const result = await this.#api.request(operation, args);
        if (epoch !== this.#state.epoch || this.#closed) return;
        if (operation === "logout_route_api_v1_auth_logout_post") {
          this.#clear("anonymous", "You have signed out.");
        } else {
          const session = result as components["schemas"]["SessionView"];
          const remaining = Date.parse(session.expires_at) - Date.now();
          if (!Number.isFinite(remaining) || remaining <= 0) {
            this.#clear(
              "unavailable",
              "Session timing could not be verified. Check your clock and try again.",
            );
            return;
          }
          this.#set({
            status: "ready",
            epoch,
            user: session.user,
            expiresAt: session.expires_at,
          });
          this.#expiry = setTimeout(
            () =>
              this.#clear("anonymous", "Your session expired. Sign in again."),
            Math.min(remaining, 28_800_000),
          );
        }
      } catch (error) {
        if (epoch !== this.#state.epoch || this.#closed) return;
        if (error instanceof ApiFailure && error.code === "unauthenticated") {
          this.#clear(
            "anonymous",
            operation === "login_route_api_v1_auth_login_post"
              ? "Sign-in was not accepted. Check your workspace and credentials."
              : "Sign in to continue.",
          );
        } else if (
          error instanceof ApiFailure &&
          error.status === 403 &&
          operation !== "logout_route_api_v1_auth_logout_post"
        ) {
          // Sign-in and session checks answer 403 only when the tenant is suspended (ADR-0051).
          this.#clear(
            "suspended",
            "This workspace is suspended. Contact your lab operator.",
          );
        } else {
          this.#clear(
            "unavailable",
            operation === "logout_route_api_v1_auth_logout_post"
              ? "Local information is hidden. Sign-out could not be confirmed. Check the session before continuing."
              : "The session could not be verified. Check the connection and try again.",
          );
        }
      }
    };
    this.#auth = work();
    try {
      await this.#auth;
    } finally {
      this.#auth = undefined;
      if (broadcast) this.#notify("settled", notification);
    }
  }

  refresh = async (): Promise<void> => {
    if (this.#closed || !this.#mayRestore()) return;
    if (this.#auth) {
      await this.#auth;
      if (this.#state.status !== "checking") return;
    }
    // Visibility or a remote transition can change while a prior check settles.
    if (this.#closed || !this.#mayRestore()) return;
    return this.#authenticate("me_api_v1_auth_me_get", {}, false);
  };
  login = (body: Inputs["login_route_api_v1_auth_login_post"]["body"]) =>
    this.#authenticate("login_route_api_v1_auth_login_post", { body }, true);
  logout = () =>
    this.#authenticate("logout_route_api_v1_auth_logout_post", {}, true);
  showSignIn = () => this.#clear("anonymous");

  async request<K extends OperationId>(
    operation: K,
    args: Inputs[NoInfer<K>],
    signal?: AbortSignal,
  ): Promise<Outputs[K]> {
    const epoch = this.#state.epoch;
    if (this.#state.status !== "ready")
      throw new ApiFailure("session_required", "not_sent");
    try {
      const result = await this.#api.request(operation, args, { signal });
      if (epoch !== this.#state.epoch)
        throw new ApiFailure("session_changed", "unknown");
      return result;
    } catch (error) {
      if (
        epoch === this.#state.epoch &&
        error instanceof ApiFailure &&
        error.code === "unauthenticated"
      ) {
        this.#clear(
          "anonymous",
          "Your session is no longer active. Sign in again.",
        );
      }
      throw error;
    }
  }
}
