import type { Generation } from "./assistance-draft.ts";

/** Backoff between read-only polls of the AI summary state (ADR-0063). */
export const POLL_DELAYS_MS = [2000, 3000, 5000, 8000, 10000] as const;
/** Polling stops once this much scheduled waiting has been spent (hidden time is not spent). */
export const POLL_LIMIT_MS = 60_000;

/** The wait before poll number `attempt` (0-based), or null once polling must stop. */
export function pollDelay(attempt: number): number | null {
  let spent = 0;
  for (let index = 0; index < attempt; index++)
    spent += POLL_DELAYS_MS[Math.min(index, POLL_DELAYS_MS.length - 1)];
  if (spent >= POLL_LIMIT_MS) return null;
  return POLL_DELAYS_MS[Math.min(attempt, POLL_DELAYS_MS.length - 1)];
}

export function isWorking(state: Generation["state"]): boolean {
  return state === "pending" || state === "running";
}

const unavailable =
  "An AI-assisted summary could not be prepared. The explanation shown is complete.";
const reasons: Record<string, string> = {
  timeout: "The AI-assisted summary took too long to prepare.",
  rate_limited: "The AI service was busy, so no summary was prepared.",
  unavailable: unavailable,
  invalid_output:
    "An AI-assisted summary was discarded because it did not pass the evidence checks.",
  unsupported_claim:
    "An AI-assisted summary was discarded because it did not pass the evidence checks.",
  stale_evidence:
    "An AI-assisted summary was discarded because the evidence changed.",
  superseded:
    "An AI-assisted summary was discarded because the evidence changed.",
  expired: "The prepared AI-assisted summary expired.",
};

/** Fixed, closed text per reason: model output and provider detail are never shown. */
export function failureText(reason: Generation["reason"]): string {
  return (reason && reasons[reason]) || unavailable;
}
