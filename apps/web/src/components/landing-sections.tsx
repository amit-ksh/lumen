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

/** Facts about the product itself, not measurements or customer numbers. */
const facts = [
  { value: "0", label: "agents installed on a device" },
  { value: "0 B", label: "packet payload stored" },
  { value: "8", label: "explainable rule families" },
  { value: "QNX 8.0", label: "synthetic lab device" },
];
const steps = [
  {
    icon: Radar01Icon,
    title: "Passive sensor",
    text: "Zeek reads metadata from a mirror port.",
  },
  {
    icon: Activity01Icon,
    title: "Authenticated metadata",
    text: "Each sensor has its own credential. Replays never duplicate.",
  },
  {
    icon: DocumentValidationIcon,
    title: "Deterministic rules",
    text: "Versioned rules explain every signal.",
  },
  {
    icon: Briefcase01Icon,
    title: "Human investigation",
    text: "People decide. Every action is audited.",
  },
];
const qnxFlow = [
  {
    icon: CpuIcon,
    title: "Synthetic QNX 8.0 device",
    text: "Real-time threads and a resource manager. Not a medical device.",
  },
  {
    icon: NetworkIcon,
    title: "Hypervisor tap",
    text: "QEMU copies packets outside the guest, like a SPAN port.",
  },
  {
    icon: FilterIcon,
    title: "Header-only sanitizer",
    text: "Refuses any file that still holds payload bytes.",
  },
  {
    icon: Search01Icon,
    title: "Zeek, then Lumen",
    text: "Connection metadata in, explained alerts out.",
  },
];
const limits = [
  {
    icon: ComputerIcon,
    title: "No agent, no image changes",
    text: "Nothing is installed on a device.",
  },
  {
    icon: Activity01Icon,
    title: "Metadata only",
    text: "Payloads are never inspected or stored.",
  },
  {
    icon: AlertCircleIcon,
    title: "Signals, not verdicts",
    text: "An alert is not confirmed compromise.",
  },
  {
    icon: Radar01Icon,
    title: "Silence is a gap",
    text: "Missing data is not proof of safety.",
  },
  {
    icon: Settings01Icon,
    title: "No device control",
    text: "No blocking, isolation or remote command.",
  },
  {
    icon: InformationCircleIcon,
    title: "No clinical use",
    text: "No clinical, compliance or certification claim.",
  },
];

export function LandingSections() {
  return (
    <>
      <section className="lx-facts" aria-label="Lumen at a glance">
        <ul>
          {facts.map((fact, index) => (
            <li key={fact.label} style={{ "--i": index } as CSSProperties}>
              <strong>{fact.value}</strong>
              <span>{fact.label}</span>
            </li>
          ))}
        </ul>
      </section>
      <section
        className="landing-section lx-band"
        id="how"
        aria-labelledby="how-heading"
      >
        <h2 id="how-heading" className="section-title">
          How it works
        </h2>
        <p className="lx-lead">From a mirror port to a human decision.</p>
        <ol className="step-grid">
          {steps.map((step, index) => (
            <li
              key={step.title}
              className="step-card"
              style={{ "--i": index } as CSSProperties}
            >
              <span className="step-index" aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="step-icon">
                <Icon icon={step.icon} size={22} strokeWidth={2} />
              </span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>
      <section
        className="landing-section"
        id="qnx"
        aria-labelledby="qnx-heading"
      >
        <h2 id="qnx-heading" className="section-title">
          Built alongside QNX 8.0
        </h2>
        <p className="lx-lead">
          A synthetic device in a lab VM. Lumen runs no code on it.
        </p>
        <figure className="qnx-figure">
          <ol className="qnx-flow">
            {qnxFlow.map((step, index) => (
              <li
                key={step.title}
                className="qnx-node"
                style={{ "--i": index } as CSSProperties}
              >
                <span className="step-icon">
                  <Icon icon={step.icon} size={22} strokeWidth={2} />
                </span>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
          <figcaption>
            Lab demo under QEMU. Not a statement about real devices.
          </figcaption>
        </figure>
      </section>
      <section
        className="landing-section"
        id="boundaries"
        aria-labelledby="boundaries-heading"
      >
        <h2 id="boundaries-heading" className="section-title">
          Boundaries and limitations
        </h2>
        <p className="lx-lead">What Lumen will never do.</p>
        <ul className="limit-grid">
          {limits.map((item, index) => (
            <li
              key={item.title}
              className="limit-card"
              style={{ "--i": index } as CSSProperties}
            >
              <span className="step-icon">
                <Icon icon={item.icon} size={20} strokeWidth={2} />
              </span>
              <div>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
