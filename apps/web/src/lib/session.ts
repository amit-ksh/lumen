"use client";

import { QueryClient } from "@tanstack/react-query";
import { ApiFailure, BrowserApi } from "./api/client.ts";
import type { Inputs, OperationId, Outputs } from "./api/client.ts";
import type { components } from "./api/generated/schema.d.ts";

type User = components["schemas"]["UserView"];
export type SessionState = {
  status:
    "checking" | "anonymous" | "ready" | "unavailable" | "suspended" | "mfa";
  epoch: number;
  user?: User;
  expiresAt?: string;
  message?: string;
  /** Second sign-in step; no session exists while this is set (ADR-0052). */
  challenge?: { kind: "mfa" | "enroll"; expiresAt: string };
  /** Shown once after enrollment through a sign-in challenge. */
  recoveryCodes?: string[];
};
type MfaOperation =
  | "verify_api_v1_auth_mfa_verify_post"
  | "challenge_confirm_api_v1_auth_mfa_challenge_enrollment_confirm_post";
type PublicOperation =
  | "public_providers_api_v1_auth_oidc_providers_get"
  | "start_api_v1_auth_oidc_start_post";
type LoginChallenge = components["schemas"]["MfaChallengeView"];
function sameIdentity(before: User | undefined, after: User): boolean {
  return (
    before !== undefined &&
    before.id === after.id &&
    before.tenant_id === after.tenant_id &&
    before.role === after.role &&
    before.version === after.version &&
    before.active === after.active
  );
}
/** The routine message of a plain "not signed in" check; it does not need the person's attention. */
export const SIGN_IN_PROMPT = "Sign in to continue.";
/** A session this page was using is gone (signed out elsewhere, revoked or expired early). */
export const SESSION_ENDED = "Your session ended. Sign in again.";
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
  #challenge: { token: string; kind: "mfa" | "enroll" } | undefined;
  #mayRestore: () => boolean = () => true;
  #lastVerified = 0;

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

  /** True once this page has held a ready session; a later loss then needs the person. */
  #hadSession = false;
  #set(state: SessionState) {
    if (state.status === "ready") this.#hadSession = true;
    this.#state = state;
    for (const listener of this.#listeners) listener();
  }
  #clear(status: SessionState["status"] = "checking", message?: string) {
    clearTimeout(this.#expiry);
    this.#challenge = undefined;
    this.#api.forgetSession();
    this.queries.clear();
    this.#set({ status, epoch: this.#state.epoch + 1, message });
  }
  suspend = () => {
    // A sign-in challenge lives in memory only; switching windows must not discard it.
    if (!this.#closed && this.#state.status !== "mfa") this.#clear();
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
      | "logout_route_api_v1_auth_logout_post"
      | MfaOperation,
    args: Inputs[typeof operation],
    broadcast: boolean,
    quiet = false,
  ): Promise<void> {
    if (this.#closed || this.#auth)
      throw new ApiFailure("session_busy", "not_sent");
    // A quiet check keeps the visible workspace, drafts and cache while it re-verifies the
    // same identity. It is only used from a ready session; any difference or failure falls
    // through to the normal hidden path below.
    quiet = quiet && this.#state.status === "ready";
    if (!quiet) {
      // Logout must retain its current CSRF until BrowserApi captures it at request start.
      clearTimeout(this.#expiry);
      this.queries.clear();
      this.#set({ status: "checking", epoch: this.#state.epoch + 1 });
    }
    let epoch = this.#state.epoch;
    const verified = this.#state.user;
    const notification = broadcast ? crypto.randomUUID() : "";
    if (broadcast) this.#notify("begin", notification);
    const work = async () => {
      try {
        const result = await this.#api.request(operation, args);
        if (epoch !== this.#state.epoch || this.#closed) return;
        if (operation === "logout_route_api_v1_auth_logout_post") {
          this.#clear("anonymous", "You have signed out.");
        } else if (
          typeof (result as Partial<LoginChallenge>).challenge_token ===
          "string"
        ) {
          const challenge = result as LoginChallenge;
          const kind = challenge.status === "mfa_required" ? "mfa" : "enroll";
          const remaining = Date.parse(challenge.expires_at) - Date.now();
          if (!Number.isFinite(remaining) || remaining <= 0) {
            this.#clear("anonymous", "Sign-in timed out. Sign in again.");
            return;
          }
          this.#challenge = { token: challenge.challenge_token, kind };
          this.#set({
            status: "mfa",
            epoch,
            challenge: { kind, expiresAt: challenge.expires_at },
          });
          this.#expiry = setTimeout(
            () =>
              this.#clear(
                "anonymous",
                "The second sign-in step timed out. Sign in again.",
              ),
            Math.min(remaining, 600_000),
          );
        } else {
          const session = result as components["schemas"]["SessionView"] & {
            recovery_codes?: string[];
          };
          this.#challenge = undefined;
          const remaining = Date.parse(session.expires_at) - Date.now();
          if (!Number.isFinite(remaining) || remaining <= 0) {
            this.#clear(
              "unavailable",
              "Session timing could not be verified. Check your clock and try again.",
            );
            return;
          }
          const unchanged = quiet && sameIdentity(verified, session.user);
          if (quiet && !unchanged) {
            // A different account, role or version: drop everything and remount.
            this.queries.clear();
            epoch += 1;
          }
          clearTimeout(this.#expiry);
          this.#set({
            status: "ready",
            epoch,
            user: unchanged ? verified : session.user,
            expiresAt: session.expires_at,
            recoveryCodes: unchanged
              ? this.#state.recoveryCodes
              : session.recovery_codes,
          });
          this.#expiry = setTimeout(
            () =>
              this.#clear("anonymous", "Your session expired. Sign in again."),
            Math.min(remaining, 28_800_000),
          );
        }
      } catch (error) {
        if (epoch !== this.#state.epoch || this.#closed) return;
        if (this.#retryable(operation, error, epoch)) return;
        if (error instanceof ApiFailure && error.code === "unauthenticated") {
          this.#clear(
            "anonymous",
            operation === "login_route_api_v1_auth_login_post"
              ? "Sign-in was not accepted. Check your workspace and credentials."
              : this.#hadSession
                ? SESSION_ENDED
                : SIGN_IN_PROMPT,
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

  /** A refused code keeps the challenge, so the person can retry without starting over. */
  #retryable(operation: string, error: unknown, epoch: number): boolean {
    const held = this.#challenge;
    if (
      !held ||
      !(error instanceof ApiFailure) ||
      (operation !== "verify_api_v1_auth_mfa_verify_post" &&
        operation !==
          "challenge_confirm_api_v1_auth_mfa_challenge_enrollment_confirm_post")
    )
      return false;
    if (error.status !== 401 && error.status !== 429) return false;
    const previous = this.#state.challenge;
    this.#set({
      status: "mfa",
      epoch,
      challenge: previous ?? { kind: held.kind, expiresAt: "" },
      message:
        error.status === 429
          ? "Too many attempts. Wait a minute, then try again."
          : "That code was not accepted. Check it and try again, or start over.",
    });
    return true;
  }

  /**
   * Focus, online and page-show recheck. A ready session is verified in place, so an open
   * dialog and its draft survive when the identity is unchanged. Anything else uses refresh().
   */
  revalidate = async (): Promise<void> => {
    if (this.#closed || !this.#mayRestore()) return;
    if (this.#state.status !== "ready") return this.refresh();
    if (this.#auth) return;
    const now = Date.now();
    if (now - this.#lastVerified < 1_000) return;
    this.#lastVerified = now;
    return this.#authenticate("me_api_v1_auth_me_get", {}, false, true);
  };
  refresh = async (): Promise<void> => {
    if (this.#closed || !this.#mayRestore()) return;
    if (this.#state.status === "mfa") return;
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
  verifyMfa = async (code: string) => {
    if (!this.#challenge) throw new ApiFailure("session_required", "not_sent");
    return this.#authenticate(
      "verify_api_v1_auth_mfa_verify_post",
      { body: { challenge_token: this.#challenge.token, code } },
      true,
    );
  };
  beginChallengeEnrollment = async () => {
    if (!this.#challenge) throw new ApiFailure("session_required", "not_sent");
    return this.#api.request(
      "challenge_begin_api_v1_auth_mfa_challenge_enrollment_post",
      { body: { challenge_token: this.#challenge.token } },
    );
  };
  confirmChallengeEnrollment = async (code: string) => {
    if (!this.#challenge) throw new ApiFailure("session_required", "not_sent");
    return this.#authenticate(
      "challenge_confirm_api_v1_auth_mfa_challenge_enrollment_confirm_post",
      { body: { challenge_token: this.#challenge.token, code } },
      true,
    );
  };
  acknowledgeRecoveryCodes = () => {
    if (this.#state.recoveryCodes)
      this.#set({ ...this.#state, recoveryCodes: undefined });
  };
  /** Pre-session calls (provider list, SSO start); they never touch the session. */
  publicRequest<K extends PublicOperation>(
    operation: K,
    args: Inputs[NoInfer<K>],
  ): Promise<Outputs[K]> {
    return this.#api.request(operation, args);
  }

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
