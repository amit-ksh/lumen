import type { Metadata } from "next";
import Link from "next/link";
import {
  AlertCircleIcon,
  Activity01Icon,
  ArrowLeft01Icon,
  Briefcase01Icon,
  ComputerIcon,
  DocumentValidationIcon,
  Layers01Icon,
  Radar01Icon,
  SecurityLockIcon,
  Cancel01Icon,
  Time01Icon,
  UserGroupIcon,
} from "@hugeicons/core-free-icons";
import { Icon } from "../../components/ui";
import { LumenLogo } from "../../components/lumen-logo";
import { ThemeToggle } from "../../components/theme-toggle";
import "../landing.css";
import "../security.css";

export const metadata: Metadata = {
  title: "Security and boundaries",
  description:
    "How Lumen is built and what it does not do. A synthetic lab prototype: agentless, metadata only, deterministic rules, a human decides.",
};

const principles = [
  {
    icon: Radar01Icon,
    title: "Agentless by design",
    text: "A passive sensor reads network metadata from a mirror port or tap. Nothing is installed on a device and no device image changes.",
  },
  {
    icon: Activity01Icon,
    title: "Header-only metadata",
    text: "Lumen keeps connection facts such as addresses, ports, times and byte counters. It never inspects, stores or forwards packet payloads. Metadata can still be sensitive, so it is treated that way.",
  },
  {
    icon: DocumentValidationIcon,
    title: "Deterministic, versioned rules",
    text: "Every alert names the rule, its version and a specification digest. The same input gives the same result. Severity, evidence confidence and identity confidence are three separate fields.",
  },
  {
    icon: Briefcase01Icon,
    title: "A human decides",
    text: "People review evidence, add notes and set status. Nothing is closed, suppressed or resolved automatically. Optional AI drafts are off by default and can never create facts or change severity.",
  },
  {
    icon: Layers01Icon,
    title: "Tenant isolation",
    text: "Every tenant-owned read and write is scoped by tenant on the server. A sensor's identity and tenant come from its credential, never from the content it sends.",
  },
  {
    icon: UserGroupIcon,
    title: "Sign-in in the lab",
    text: "Sessions live in protected cookies. Accounts can add a time-based second factor, and an OIDC sign-in is available in the lab. Sensor tokens are stored hashed and shown once.",
  },
  {
    icon: SecurityLockIcon,
    title: "Audit chain with a local anchor",
    text: "Administrative and investigative actions are written to a hash-chained audit log. A local lab object store with write-once locking can hold anchors. It is a lab store, not independent custody.",
  },
  {
    icon: Time01Icon,
    title: "Retention you control",
    text: "Retention periods are configurable. Expiry and erasure are previewed and approved by an administrator before anything is removed.",
  },
];

const nots = [
  "Does not install an agent or ask for a change to any device.",
  "Does not see processes, files, firmware, syscalls or anything inside a device.",
  "Does not read packet payloads.",
  "Does not block, isolate, reboot or send any command to a device or network.",
  "Does not advise disconnecting, disabling, replacing or removing a device from clinical service.",
  "Does not confirm compromise. An alert is an investigative signal for a person to review.",
  "Does not treat silence as safe or as unsafe. A missing sensor is a telemetry gap.",
  "Does not make clinical, regulatory, certification or compliance claims.",
  "Does not use patient data. Only synthetic lab data belongs here.",
  "Has not been validated on real hospital traffic or production networks.",
  "Does not use AI to detect anything. Detection rules are deterministic.",
  "Gives no availability, performance or support guarantee.",
];

export default function SecurityPage() {
  return (
    <div className="landing">
      <div className="landing-shell">
        <header className="landing-header">
          <LumenLogo size={34} />
          <nav aria-label="Site">
            <Link href="/">
              <Icon icon={ArrowLeft01Icon} size={18} />
              Home
            </Link>
            <ThemeToggle />
          </nav>
        </header>
        <main id="main-content" className="security-main">
          <div className="security-hero">
            <p className="eyebrow">Security and boundaries</p>
            <h1>What Lumen is, and what it is not</h1>
            <p>
              Lumen is a local-lab prototype for agentless monitoring of network
              metadata around medical-device networks. It runs on synthetic lab
              data. It is not certified, not a clinical tool and not a statement
              about any real device or network.
            </p>
            <p className="security-pill">
              <Icon icon={AlertCircleIcon} size={20} strokeWidth={2} />
              Synthetic lab data · investigative signals, not confirmed
              compromise
            </p>
          </div>
          <section
            className="landing-section"
            aria-labelledby="architecture-heading"
          >
            <h2 id="architecture-heading" className="section-title">
              How it is built, in plain words
            </h2>
            <ul className="limit-grid">
              {principles.map((item) => (
                <li key={item.title} className="limit-card">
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
          <section className="landing-section" aria-labelledby="not-heading">
            <h2 id="not-heading" className="section-title">
              What Lumen does not do
            </h2>
            <ul className="not-list">
              {nots.map((item) => (
                <li key={item}>
                  <span aria-hidden="true">
                    <Icon icon={Cancel01Icon} size={18} strokeWidth={2} />
                  </span>
                  {item}
                </li>
              ))}
            </ul>
          </section>
          <section className="demo-notice" aria-label="Lab notice">
            <Icon icon={ComputerIcon} size={32} strokeWidth={2} />
            <p>
              <strong>Lab only.</strong> Do not enter patient data, PHI or
              production captures. Report a concern to your lab operator.
            </p>
          </section>
        </main>
        <footer className="landing-footer">
          <span>Lumen · Synthetic metadata only</span>
          <Link href="/">Back to Lumen</Link>
        </footer>
      </div>
    </div>
  );
}
