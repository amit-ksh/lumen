"use client";

import { browserOperations } from "./generated/operations.ts";
import type { Inputs, OperationId, Outputs } from "./generated/operations.ts";
import * as validators from "./generated/validators.cjs";

export type { Inputs, OperationId, Outputs };

export type FailureCode =
  | "invalid_request"
  | "session_required"
  | "session_changed"
  | "session_busy"
  | "unauthenticated"
  | "forbidden"
  | "not_found"
  | "conflict"
  | "rate_limited"
  | "unavailable"
  | "invalid_response"
  | "network"
  | "timeout"
  | "aborted";

const messages: Record<FailureCode, string> = {
  invalid_request: "Check the request and try again.",
  session_required: "Refresh your session before making this change.",
  session_changed: "The session changed. Refresh the information shown.",
  session_busy: "A session change is in progress. Wait for it to finish.",
  unauthenticated: "Sign in to continue.",
  forbidden: "This action is not allowed for the current session.",
  not_found: "The requested resource is unavailable.",
  conflict: "The resource changed. Refresh it before trying again.",
  rate_limited: "Too many requests. Wait before trying again.",
  unavailable: "The service is unavailable. Try again later.",
  invalid_response:
    "The service returned an unexpected response. Refresh before continuing.",
  network: "The service could not be reached.",
  timeout: "The request timed out.",
  aborted: "The request was cancelled.",
};

export class ApiFailure extends Error {
  readonly name = "ApiFailure";
  readonly code: FailureCode;
  readonly outcome: "not_sent" | "rejected" | "unknown";
  readonly status?: number;
  readonly requestId?: string;
  readonly retryAfterSeconds?: number;
  constructor(
    code: FailureCode,
    outcome: "not_sent" | "rejected" | "unknown",
    status?: number,
    requestId?: string,
    retryAfterSeconds?: number,
  ) {
    super(messages[code]);
    this.code = code;
    this.outcome = outcome;
    this.status = status;
    this.requestId = requestId;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

type Json = null | string | number | boolean | Json[] | { [key: string]: Json };
const MAX_RESPONSE = 1_048_576;
const MAX_REQUEST = 262_144;
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const unsafeKeys = new Set(["__proto__", "prototype", "constructor"]);

function jsonValue(value: unknown, depth = 0, budget = { left: 50_000 }): Json {
  if (depth > 50 || --budget.left < 0) throw new Error("invalid_json");
  if (value === null || typeof value === "boolean") return value;
  if (typeof value === "string") {
    if (value.length > MAX_RESPONSE || /[\uD800-\uDFFF]/u.test(value))
      throw new Error("invalid_json");
    return value;
  }
  if (typeof value === "number") {
    if (
      !Number.isFinite(value) ||
      (Number.isInteger(value) && !Number.isSafeInteger(value))
    ) {
      throw new Error("invalid_json");
    }
    return value;
  }
  if (Array.isArray(value))
    return value.map((item) => jsonValue(item, depth + 1, budget));
  if (
    typeof value !== "object" ||
    Object.getPrototypeOf(value) !== Object.prototype
  ) {
    throw new Error("invalid_json");
  }
  const result: { [key: string]: Json } = {};
  for (const [key, descriptor] of Object.entries(
    Object.getOwnPropertyDescriptors(value),
  )) {
    if (unsafeKeys.has(key) || !Object.hasOwn(descriptor, "value"))
      throw new Error("invalid_json");
    if (descriptor.value !== undefined)
      result[key] = jsonValue(descriptor.value, depth + 1, budget);
  }
  return result;
}

function validator(phase: "request" | "response", operation: OperationId) {
  return validators[`${phase}_${operation}`];
}

function abortable<T>(promise: Promise<T>, signal: AbortSignal): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const abort = () => reject(new Error("request_aborted"));
    promise
      .then(resolve, reject)
      .finally(() => signal.removeEventListener("abort", abort));
    if (signal.aborted) abort();
    else signal.addEventListener("abort", abort, { once: true });
  });
}

async function responseJson(
  response: Response,
  signal: AbortSignal,
): Promise<Json> {
  const type = response.headers
    .get("content-type")
    ?.split(";")
    .map((part) => part.trim().toLowerCase());
  if (
    type?.[0] !== "application/json" ||
    type.slice(1).some((part) => !/^charset=(?:utf-8|"utf-8")$/.test(part))
  ) {
    void response.body?.cancel().catch(() => undefined);
    throw new Error("invalid_response");
  }
  const length = response.headers.get("content-length");
  if (
    length !== null &&
    (!/^\d{1,10}$/.test(length) || Number(length) > MAX_RESPONSE)
  ) {
    void response.body?.cancel().catch(() => undefined);
    throw new Error("invalid_response");
  }
  if (!response.body) throw new Error("invalid_response");
  const reader = response.body.getReader();
  const cancel = () => {
    void reader.cancel().catch(() => undefined);
  };
  signal.addEventListener("abort", cancel, { once: true });
  let received = 0,
    text = "",
    complete = false;
  const decoder = new TextDecoder("utf-8", { fatal: true });
  try {
    while (true) {
      const chunk = await abortable(reader.read(), signal);
      if (chunk.done) {
        complete = true;
        break;
      }
      received += chunk.value.byteLength;
      if (received > MAX_RESPONSE) throw new Error("invalid_response");
      text += decoder.decode(chunk.value, { stream: true });
    }
    text += decoder.decode();
    const encoding = response.headers.get("content-encoding")?.toLowerCase();
    if (
      length !== null &&
      (!encoding || encoding === "identity") &&
      Number(length) !== received
    )
      throw new Error("invalid_response");
    return jsonValue(JSON.parse(text));
  } finally {
    signal.removeEventListener("abort", cancel);
    if (!complete) cancel();
    reader.releaseLock();
  }
}

function httpCode(status: number): FailureCode {
  if (status === 401) return "unauthenticated";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 409) return "conflict";
  if (status === 429) return "rate_limited";
  return status >= 500 || status === 408 ? "unavailable" : "invalid_request";
}

export class BrowserApi {
  #csrf: string | undefined;
  #generation = 0;
  #changing = false;
  #pending = new Set<AbortController>();
  readonly #fetch: typeof fetch;
  readonly #timeout: number;

  constructor(options: { fetch?: typeof fetch; timeoutMs?: number } = {}) {
    this.#fetch =
      options.fetch ??
      ((input, init) => {
        if (typeof window === "undefined") throw new Error("browser_required");
        return globalThis.fetch(input, init);
      });
    this.#timeout = options.timeoutMs ?? 10_000;
    if (
      !Number.isInteger(this.#timeout) ||
      this.#timeout < 1 ||
      this.#timeout > 30_000
    ) {
      throw new ApiFailure("invalid_request", "not_sent");
    }
  }

  get generation(): number {
    return this.#generation;
  }

  forgetSession(): void {
    this.#csrf = undefined;
    this.#generation++;
    for (const controller of this.#pending) controller.abort();
    this.#pending.clear();
  }

  async request<K extends OperationId>(
    operation: K,
    args: Inputs[NoInfer<K>],
    options: { signal?: AbortSignal } = {},
  ): Promise<Outputs[K]> {
    const metadata = Object.hasOwn(browserOperations, operation)
      ? browserOperations[operation]
      : undefined;
    if (!metadata) throw new ApiFailure("invalid_request", "not_sent");
    if (this.#changing) throw new ApiFailure("session_busy", "not_sent");
    if (options.signal?.aborted) throw new ApiFailure("aborted", "not_sent");
    let input: {
      path?: Record<string, Json>;
      query?: Record<string, Json>;
      body?: Json;
    };
    let body: string | undefined;
    try {
      const clean = jsonValue(args);
      if (!validator("request", operation)(clean))
        throw new Error("invalid_request");
      input = clean as typeof input;
      body = input.body === undefined ? undefined : JSON.stringify(input.body);
      if (
        body !== undefined &&
        new TextEncoder().encode(body).byteLength > MAX_REQUEST
      )
        throw new Error("invalid_request");
    } catch {
      throw new ApiFailure("invalid_request", "not_sent");
    }
    const csrf = this.#csrf;
    if (metadata.csrf && !csrf)
      throw new ApiFailure("session_required", "not_sent");
    const changing = metadata.session !== "none";
    if (changing) {
      this.forgetSession();
      this.#changing = true;
    }
    const generation = this.#generation;
    const controller = new AbortController();
    this.#pending.add(controller);
    const abort = () => controller.abort();
    options.signal?.addEventListener("abort", abort, { once: true });
    let timedOut = false,
      sent = false,
      response: Response | undefined;
    const timeout = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, this.#timeout);
    const mutation = metadata.method !== "GET";
    try {
      const pathname = metadata.path.replace(
        /\{([^}]+)\}/g,
        (_, name: string) => encodeURIComponent(String(input.path?.[name])),
      );
      const query = new URLSearchParams();
      for (const [key, value] of Object.entries(input.query ?? {})) {
        if (value !== null) query.set(key, String(value));
      }
      const url = pathname + (query.size ? `?${query}` : "");
      if (url.length > 8192)
        throw new ApiFailure("invalid_request", "not_sent");
      const headers: Record<string, string> = { Accept: "application/json" };
      if (body !== undefined) headers["Content-Type"] = "application/json";
      if (metadata.csrf) headers["X-CSRF-Token"] = csrf!;
      sent = true;
      response = await abortable(
        this.#fetch(url, {
          method: metadata.method,
          credentials: "same-origin",
          mode: "same-origin",
          cache: "no-store",
          redirect: "error",
          referrerPolicy: "no-referrer",
          headers,
          body,
          signal: controller.signal,
        }),
        controller.signal,
      );
      if (generation !== this.#generation)
        throw new ApiFailure(
          "session_changed",
          mutation ? "unknown" : "rejected",
        );
      if (!response.ok) {
        void response.body?.cancel().catch(() => undefined);
        if (response.status === 401) this.forgetSession();
        const rawId = response.headers.get("x-request-id");
        const retry = response.headers.get("retry-after");
        throw new ApiFailure(
          httpCode(response.status),
          mutation && (response.status >= 500 || response.status === 408)
            ? "unknown"
            : "rejected",
          response.status,
          rawId && uuid.test(rawId) ? rawId : undefined,
          response.status === 429 &&
            retry &&
            /^\d{1,4}$/.test(retry) &&
            Number(retry) <= 3600
            ? Number(retry)
            : undefined,
        );
      }
      if (response.status !== metadata.status || response.redirected)
        throw new Error("invalid_response");
      const result = await responseJson(response, controller.signal);
      if (generation !== this.#generation)
        throw new ApiFailure(
          "session_changed",
          mutation ? "unknown" : "rejected",
        );
      if (!validator("response", operation)(result))
        throw new Error("invalid_response");
      if (metadata.session === "establish") {
        const body = result as { csrf_token?: Json; challenge_token?: Json };
        // A sign-in that needs a second step returns a challenge and no session (ADR-0052).
        if (typeof body.challenge_token !== "string") {
          if (typeof body.csrf_token !== "string")
            throw new Error("invalid_response");
          this.#csrf = body.csrf_token;
        }
      }
      return result as Outputs[K];
    } catch (error) {
      if (error instanceof ApiFailure) throw error;
      const outcome = sent ? (mutation ? "unknown" : "rejected") : "not_sent";
      const code =
        generation !== this.#generation
          ? "session_changed"
          : timedOut
            ? "timeout"
            : controller.signal.aborted
              ? "aborted"
              : response
                ? "invalid_response"
                : "network";
      throw new ApiFailure(code, outcome);
    } finally {
      clearTimeout(timeout);
      options.signal?.removeEventListener("abort", abort);
      this.#pending.delete(controller);
      if (changing) this.#changing = false;
    }
  }
}
