"use client";

/**
 * How an identity was established, with the confidence it earns. Static mappings are the only
 * source the connection rules rely on; DHCP and ARP are passive context for human review and are
 * never presented as proof (ADR-0048).
 */
const labels = {
  static_ip: "Static mapping",
  dhcp_lease: "DHCP lease",
  arp_observation: "ARP observation",
  unresolved: "Unresolved",
} as const;

const explanations = {
  static_ip: "Approved static configuration.",
  dhcp_lease:
    "An approved hardware binding plus a current lease. Passive, medium confidence.",
  arp_observation:
    "An approved hardware binding plus a recent ARP sighting. Passive, low confidence.",
  unresolved: "No approved identity could be established.",
} as const;

export type IdentityMethod = keyof typeof labels;

export function IdentityMethodBadge({
  method,
  confidence,
}: {
  method: IdentityMethod;
  confidence: string;
}) {
  return (
    <span
      className={method === "unresolved" ? "pill neutral" : "pill"}
      title={explanations[method]}
    >
      {labels[method]} · confidence {confidence}
    </span>
  );
}

export function IdentityConfidenceCopy() {
  return (
    <p className="small">
      Passive identity is investigative context. A hardware address can be
      spoofed, and a changed or conflicting address is a signal for human
      review, not a confirmed compromise.
    </p>
  );
}
