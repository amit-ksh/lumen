import type { CSSProperties } from "react";
import {
  AlertCircleIcon,
  Activity01Icon,
  Briefcase01Icon,
  ComputerIcon,
  DocumentValidationIcon,
  Radar01Icon,
  Settings01Icon,
  InformationCircleIcon,
  CpuIcon,
  FilterIcon,
  NetworkIcon,
  Search01Icon,
} from "@hugeicons/core-free-icons";
import { Icon } from "./ui";
import { LandingPreview } from "./landing-preview";

const steps = [
  {
    icon: Radar01Icon,
    title: "Passive sensor",
    text: "Zeek reads metadata from a mirror port. Nothing is installed on a device and no target image changes.",
  },
  {
    icon: Activity01Icon,
    title: "Metadata, authenticated",
    text: "A sensor forwards connection metadata with its own credential. Replays and retries never create duplicates.",
  },
  {
    icon: DocumentValidationIcon,
    title: "Deterministic rules",
    text: "Versioned rules explain each signal. Severity, evidence confidence and identity confidence stay separate.",
  },
  {
    icon: Briefcase01Icon,
    title: "Human investigation",
    text: "People review the evidence, add notes, set status and keep an audit trail. Nothing is decided automatically.",
  },
];
const qnxFlow = [
  {
    icon: CpuIcon,
    title: "Synthetic QNX 8.0 device",
    text: "A C program with real-time priorities, a timer-pulse sampler and a /dev/lumen-sim resource manager. Not a medical device.",
  },
  {
    icon: NetworkIcon,
    title: "Hypervisor tap",
    text: "QEMU copies the guest's packets outside the guest, like a SPAN port on a virtual switch.",
  },
  {
    icon: FilterIcon,
    title: "Header-only sanitizer",
    text: "Cuts every frame at the transport header and refuses the file unless 0 payload bytes remain.",
  },
  {
    icon: Search01Icon,
    title: "Zeek, then Lumen",
    text: "A pinned Zeek reads connection metadata. Lumen applies its deterministic rules and shows the evidence.",
  },
];
const limits = [
  {
    icon: ComputerIcon,
    title: "No agent, no image changes",
    text: "Lumen never asks you to install software on a device.",
  },
  {
    icon: Activity01Icon,
    title: "Metadata only",
    text: "Packet payloads are never inspected, stored or forwarded.",
  },
  {
    icon: AlertCircleIcon,
    title: "Signals, not verdicts",
    text: "An alert is an investigative signal, not confirmed compromise.",
  },
  {
    icon: Radar01Icon,
    title: "Silence is a gap",
    text: "Missing data is a visibility gap. It is not proof of safety and not proof of compromise.",
  },
  {
    icon: Settings01Icon,
    title: "No device control",
    text: "No blocking, isolation, reboot or remote command. Observation only.",
  },
  {
    icon: InformationCircleIcon,
    title: "No clinical use",
    text: "No clinical interpretation, compliance or certification claim is made.",
  },
  {
    icon: DocumentValidationIcon,
    title: "AI drafts are optional",
    text: "Off by default. A draft never creates facts, changes severity or closes an alert.",
  },
];

export function LandingSections() {
  return (
    <>
      <section
        className="landing-section"
        id="qnx"
        aria-labelledby="qnx-heading"
      >
        <h2 id="qnx-heading" className="section-title">
          Built alongside QNX 8.0
        </h2>
        <figure className="qnx-figure">
          <ol className="qnx-flow">
            {qnxFlow.map((step, index) => (
              <li
                key={step.title}
                className="qnx-node"
                style={{ "--i": index } as CSSProperties}
              >
                <span className="step-icon">
                  <Icon icon={step.icon} size={24} strokeWidth={2} />
                </span>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
          <figcaption>
            Lab demo: a synthetic QNX 8.0 device under QEMU. Lumen runs no code
            on the device.
          </figcaption>
        </figure>
      </section>
      <section className="landing-section" aria-labelledby="preview-heading">
        <h2 id="preview-heading" className="section-title">
          See the shape of a workspace
        </h2>
        <LandingPreview />
      </section>
      <section
        className="landing-section"
        id="how"
        aria-labelledby="how-heading"
      >
        <h2 id="how-heading" className="section-title">
          How it works
        </h2>
        <ol className="step-grid">
          {steps.map((step, index) => (
            <li
              key={step.title}
              className="step-card"
              style={{ "--i": index } as CSSProperties}
            >
              <span className="step-icon">
                <Icon icon={step.icon} size={24} strokeWidth={2} />
              </span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>
      <section
        className="landing-section"
        id="boundaries"
        aria-labelledby="boundaries-heading"
      >
        <h2 id="boundaries-heading" className="section-title">
          Boundaries and limitations
        </h2>
        <ul className="limit-grid">
          {limits.map((item, index) => (
            <li
              key={item.title}
              className="limit-card"
              style={{ "--i": index } as CSSProperties}
            >
              <span className="step-icon">
                <Icon icon={item.icon} size={22} strokeWidth={2} />
              </span>
              <div>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section className="demo-notice" aria-label="Synthetic demo notice">
        <Icon icon={InformationCircleIcon} size={32} strokeWidth={2} />
        <p>
          <strong>Synthetic lab data only.</strong> Do not enter patient data,
          PHI or production captures.
        </p>
      </section>
    </>
  );
}
