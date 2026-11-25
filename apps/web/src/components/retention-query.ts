"use client";

import { useQuery } from "@tanstack/react-query";
import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client";
import { useSession } from "./session-provider";
import { identityErasurePlanRead } from "./identity-erasure-intent";
import { identityApprovalRead } from "./identity-retention-intent";
import { configurationApprovalRead } from "./configuration-retention-intent";
import {
  configurationErasurePlanRead,
  configurationErasureReceiptRead,
} from "./configuration-erasure-intent";
import {
  candidateRead,
  configurationReviewRead,
  credentialPreviewRead,
  credentialRunRead,
  eligibilityRead,
  heartbeatPreviewRead,
  heartbeatRunRead,
  identityReviewRead,
  policyRead,
  positiveErasureRead,
  positiveEvidenceRead,
  positiveExpiryRead,
  runRead,
  sessionPreviewRead,
  sessionRunRead,
  signalEvidenceRead,
} from "./retention-intent";

import { expiryRead, retiredRead } from "./investigation-retirement-intent";

type ReadOperation =
  | typeof expiryRead
  | typeof retiredRead
  | typeof policyRead
  | typeof credentialPreviewRead
  | typeof credentialRunRead
  | typeof candidateRead
  | typeof configurationReviewRead
  | typeof configurationApprovalRead
  | typeof configurationErasurePlanRead
  | typeof configurationErasureReceiptRead
  | typeof eligibilityRead
  | typeof identityReviewRead
  | typeof identityApprovalRead
  | typeof identityErasurePlanRead
  | typeof positiveErasureRead
  | typeof positiveEvidenceRead
  | typeof positiveExpiryRead
  | typeof heartbeatPreviewRead
  | typeof heartbeatRunRead
  | typeof runRead
  | typeof sessionPreviewRead
  | typeof sessionRunRead
  | typeof signalEvidenceRead;

export function useRetentionRead<K extends ReadOperation>(
  operation: K,
  args: Inputs[NoInfer<K>],
  check: (value: Outputs[K], tenant: string) => Outputs[K],
  enabled = true,
  scope = "retention",
) {
  const { session, state } = useSession();
  return useQuery<Outputs[K], ApiFailure>({
    queryKey: [
      state.epoch,
      state.user?.tenant_id,
      state.user?.id,
      scope,
      operation,
      args,
    ],
    queryFn: async ({ signal }) => {
      if (state.status !== "ready" || state.user?.role !== "admin")
        throw new ApiFailure("forbidden", "not_sent");
      return check(
        await session.request(operation, args, signal),
        state.user.tenant_id,
      );
    },
    enabled:
      enabled && state.status === "ready" && state.user?.role === "admin",
  });
}
