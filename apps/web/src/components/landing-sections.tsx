import type { CSSProperties } from "react";
import Link from "next/link";
import {
  AlertCircleIcon,
  ArrowRight01Icon,
  ArrowUpRight01Icon,
  CancelCircleIcon,
  CheckListIcon,
  GitForkIcon,
  MessageMultiple01Icon,
  PackageRemoveIcon,
  PlugSocketIcon,
  Scissor01Icon,
  SquareLock02Icon,
  Stethoscope02Icon,
  UserCheck01Icon,
  ViewOffIcon,
  AiBrain01Icon,
  InformationCircleIcon,
} from "@hugeicons/core-free-icons";
import { Icon } from "./ui";
import { LumenLogo } from "./lumen-logo";

/* Marketing sections below the hero. Outcome first, plain words, no figures we cannot back.
   "#sign-in" links open the sign-in dialog (see SessionGate). */

const flows = [
  ["QNX bedside simulator", "udp/5683", "214 B"],
  ["Patient monitor demo", "tcp/7400", "1.2 KB"],
  ["Telemetry hub demo", "udp/123", "76 B"],
  ["Infusion pump demo", "udp/53", "96 B"],
];
const steps = [
  {
    icon: GitForkIcon,
    title: "Mirror",
    text: "A passive sensor receives a copy of device traffic from a mirror port. Devices are never touched.",
  },
  {
    icon: Scissor01Icon,
    title: "Strip",
    text: "Every frame is cut at its header. Payload never reaches analysis or storage.",
  },
  {
    icon: CheckListIcon,
    title: "Explain",
    text: "Deterministic, versioned rules compare behaviour with approved baselines and show their working.",
  },
  {
    icon: UserCheck01Icon,
    title: "Decide",
    text: "Your team reviews the evidence and records the outcome in an audited investigation.",
  },
];
const limits = [
  { icon: PackageRemoveIcon, text: "No agents on devices" },
  { icon: ViewOffIcon, text: "No payload, ever" },
  { icon: CancelCircleIcon, text: "No blocking or remote control" },
  { icon: Stethoscope02Icon, text: "No clinical decisions" },
  { icon: AiBrain01Icon, text: "No AI verdicts" },
  { icon: AlertCircleIcon, text: "Silence reported as a gap" },
  { icon: InformationCircleIcon, text: "Synthetic lab data only" },
];
/* verbatim from docs/qnx-lab-evidence.md (recorded 2026-11-30); columns trimmed only */
const qnx = [
  ["c", "# uname -a"],
  ["", "QNX lumen-qnx 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64"],
  ["c", "# pidin -p bedside-sim"],
  ["d", "     pid tid name               prio STATE"],
  ["", "  733205   1 tmp/bedside-sim     10r SIGWAITINFO"],
  ["", "  733205   2 tmp/bedside-sim     15r RECEIVE    # resmgr"],
  ["", "  733205   3 tmp/bedside-sim     30r RECEIVE    # sampler"],
  ["", "  733205   4 tmp/bedside-sim     20r CONDVAR    # sender"],
  ["", "  733205   5 tmp/bedside-sim     10r CONDVAR    # housekeeping"],
  ["c", "# ls -l /dev/lumen-sim"],
  ["", "crw-rw-rw-  1 root root 0,   1 2026-11-30 06:32 /dev/lumen-sim"],
];

export function LandingSections() {
  return (
    <>
      <section
        className="lp-block lp-wrap"
        id="why"
        aria-labelledby="problem-title"
      >
        <div className="lp-problem">
          <div>
            <span className="lp-eyebrow">The problem</span>
            <h2 id="problem-title">
              Medical devices can&apos;t run security software.
            </h2>
          </div>
          <div className="lp-problem-copy">
            <p>
              Infusion pumps, monitors and bedside devices can&apos;t take extra
              software, so most teams can&apos;t see what those devices do on
              the network.
            </p>
            <p>
              <b>Lumen watches the network, not the device.</b> Connect one
              sensor to the network switch and see what every device sends and
              receives. Nothing is ever installed on the devices themselves.
            </p>
            <a className="button dark large" href="#how">
              See how it works
              <Icon icon={ArrowRight01Icon} size={18} />
            </a>
          </div>
        </div>
        <div className="lp-points">
          <div>
            <span className="lp-tile">
              <Icon icon={PlugSocketIcon} size={20} strokeWidth={2} />
            </span>
            <h3>Plug in, don&apos;t install</h3>
            <p>One sensor on the switch. Devices stay exactly as they are.</p>
          </div>
          <div>
            <span className="lp-tile">
              <Icon icon={MessageMultiple01Icon} size={20} strokeWidth={2} />
            </span>
            <h3>Plain-language alerts</h3>
            <p>Each alert says what changed and why it matters.</p>
          </div>
          <div>
            <span className="lp-tile">
              <Icon icon={SquareLock02Icon} size={20} strokeWidth={2} />
            </span>
            <h3>No patient data</h3>
            <p>Only traffic headers are kept, never message contents.</p>
          </div>
        </div>
      </section>

      <div className="lp-band">
        <section className="lp-wrap" aria-labelledby="outcomes-title">
          <div className="lp-head-row">
            <h2 id="outcomes-title">Why teams choose Lumen</h2>
            <p>
              <em>Clear answers</em> to the questions your team asks every week:
              what is this device talking to, why did this alert fire, and is
              patient data safe?
            </p>
          </div>
          <div className="lp-outcomes">
            <article className="lp-oc">
              <div className="lp-oc-vis" aria-hidden="true">
                <div className="lp-flows">
                  {flows.map(([name, port, size]) => (
                    <div key={name}>
                      {name}
                      <span>{port}</span>
                      <span>{size}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <h3>See every conversation</h3>
                <p>
                  Which device talks to what, on which port and how much,
                  compared with what you approved.
                </p>
              </div>
              <a className="lp-more" href="#how">
                Learn more <Icon icon={ArrowUpRight01Icon} size={18} />
              </a>
            </article>
            <article className="lp-oc hi">
              <div className="lp-oc-vis" aria-hidden="true">
                <div className="lp-why">
                  <div className="lp-why-row">
                    <span className="lp-sev">Medium</span>
                    <b>NET-004 v1</b>
                  </div>
                  <b>Connection volume above the approved limit</b>
                  <div className="lp-meter">
                    <span />
                    <i />
                  </div>
                  <div className="lp-why-row">
                    <span>observed</span>
                    <b>69,064 B</b>
                  </div>
                  <div className="lp-why-row">
                    <span>approved</span>
                    <b>32,768 B</b>
                  </div>
                </div>
              </div>
              <div>
                <h3>Every alert explains itself</h3>
                <p>
                  A versioned rule, the evidence behind it and the threshold it
                  crossed. No black box, no guessing.
                </p>
              </div>
              <a className="button white" href="#sign-in">
                Try it in the lab <Icon icon={ArrowRight01Icon} size={18} />
              </a>
            </article>
            <article className="lp-oc">
              <div className="lp-oc-vis" aria-hidden="true">
                <div className="lp-packet">
                  <span className="h1">Eth</span>
                  <span className="h2">IPv4</span>
                  <span className="h3">UDP</span>
                  <span className="pl">payload</span>
                </div>
                <div className="lp-packet-note">
                  <span>headers kept</span>
                  <span>payload_bytes 0</span>
                </div>
              </div>
              <div>
                <h3>Patient data stays out</h3>
                <p>
                  Every frame is cut at its header before analysis. Anything
                  with payload left is refused at the door.
                </p>
              </div>
              <a className="lp-more" href="#trust">
                Learn more <Icon icon={ArrowUpRight01Icon} size={18} />
              </a>
            </article>
          </div>
        </section>
      </div>

      <section className="lp-block lp-wrap" aria-labelledby="roles-title">
        <div className="lp-head-row">
          <h2 id="roles-title">
            Built for the people who keep devices running
          </h2>
          <p>
            One shared view for clinical engineering, security and audit, each
            with the detail they need and nothing they don&apos;t.
          </p>
        </div>
        <div className="lp-bento">
          <article className="lp-bc blue c5">
            <div>
              <span className="lp-tag">Clinical engineering</span>
              <h3>Know when a device starts behaving differently</h3>
            </div>
            <svg
              className="lp-spark"
              viewBox="0 0 300 90"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path
                className="area"
                d="M0 70 L40 62 L80 66 L120 48 L160 54 L200 30 L240 40 L300 18 L300 90 L0 90 Z"
              />
              <path
                className="ln"
                d="M0 70 L40 62 L80 66 L120 48 L160 54 L200 30 L240 40 L300 18"
              />
            </svg>
            <p>
              Baselines show what normal looks like for each device. New peers,
              new ports and volume changes stand out.
            </p>
          </article>
          <article className="lp-bc c4">
            <div>
              <span className="lp-tag">Security analysts</span>
              <h3>Investigate with evidence, not hunches</h3>
            </div>
            <div className="lp-bars" aria-hidden="true">
              {[40, 62, 48, 80, 56, 92, 70].map((h, k) => (
                <i
                  key={k}
                  style={{ height: `${h}%`, "--k": k } as CSSProperties}
                />
              ))}
            </div>
            <p>
              Every signal links to the records behind it, with severity and
              confidence kept separate.
            </p>
          </article>
          <article className="lp-bc pink c3">
            <div>
              <span className="lp-tag">Live lab</span>
              <h3>Try it on a real QNX workload</h3>
            </div>
            <p>
              Sign in to the synthetic lab and see the alerts a QNX 8.0 device
              raised.
            </p>
            <a className="button white" href="#sign-in">
              Open the lab
            </a>
          </article>
          <article className="lp-bc c4">
            <div>
              <span className="lp-tag">Coverage</span>
              <h3>Gaps you can trust</h3>
            </div>
            <svg className="lp-gauge" viewBox="0 0 200 110" aria-hidden="true">
              <path
                className="track"
                d="M 20 100 A 80 80 0 0 1 180 100"
                pathLength={100}
              />
              <path
                className="val"
                d="M 20 100 A 80 80 0 0 1 180 100"
                pathLength={100}
              />
              <text x="100" y="92" textAnchor="middle">
                1 of 2
              </text>
            </svg>
            <p>
              When a sensor goes quiet, Lumen calls it a gap. Silence is never
              shown as safe.
            </p>
          </article>
          <article className="lp-bc c3">
            <div>
              <span className="lp-tag">Audit</span>
              <h3>A history no one can quietly edit</h3>
            </div>
            <div className="lp-chain" aria-hidden="true">
              <span>#98</span>
              <span className="arrow">›</span>
              <span>#99</span>
              <span className="arrow">›</span>
              <span className="new">#100</span>
            </div>
            <p>Hash-chained, anchored to write-once storage.</p>
          </article>
          <article className="lp-bc c5">
            <div>
              <span className="lp-tag">Human-led</span>
              <h3>Your team makes every call</h3>
            </div>
            <ol className="lp-ol">
              <li>Lumen raises an explained signal</li>
              <li>An analyst reviews the evidence</li>
              <li>The decision is recorded, with a reason</li>
            </ol>
            <p>
              Optional AI drafts never create facts, change severity or close
              anything.
            </p>
          </article>
        </div>
      </section>

      <section
        className="lp-block lp-wrap"
        id="how"
        aria-labelledby="how-title"
      >
        <div className="lp-head-row">
          <h2 id="how-title">From mirror port to decision, in four steps</h2>
          <p>
            Lumen sits beside the network, never on the devices. Here is
            everything that happens in between.
          </p>
        </div>
        <ol className="lp-steps">
          {steps.map((step, index) => (
            <li key={step.title}>
              <span className="lp-n" aria-hidden="true">
                0{index + 1}
              </span>
              <span className="lp-tile neutral">
                <Icon icon={step.icon} size={20} strokeWidth={2} />
              </span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section
        className="lp-block lp-wrap"
        id="qnx"
        aria-labelledby="qnx-title"
      >
        <div className="lp-proof-split">
          <div>
            <span className="lp-eyebrow">Proof, not promises</span>
            <h2 id="qnx-title">Proven on a real QNX 8.0 workload</h2>
            <p>
              We built a synthetic bedside device in C for QNX 8.0, ran it under
              QEMU and pointed Lumen at its traffic. It caught a new port and a
              volume burst, using headers alone.
            </p>
            <div className="lp-facts">
              <div>
                <b>NET-002</b>
                <small>new port raised</small>
              </div>
              <div>
                <b>NET-004</b>
                <small>volume burst raised</small>
              </div>
              <div>
                <b>0 B</b>
                <small>payload kept</small>
              </div>
            </div>
          </div>
          <div className="lp-window">
            <div className="lp-window-bar" aria-hidden="true">
              <i />
              <i />
              <i />
              <span>root@lumen-qnx (synthetic lab)</span>
            </div>
            <pre
              className="lp-term"
              tabIndex={0}
              aria-label="QNX terminal session, recorded lab output"
            >
              {qnx.map(([kind, line], index) => (
                <span key={index} className={kind || undefined}>
                  {line}
                  {"\n"}
                </span>
              ))}
            </pre>
          </div>
        </div>
      </section>

      <section
        className="lp-block lp-wrap"
        id="trust"
        aria-labelledby="trust-title"
      >
        <div className="lp-head-row">
          <h2 id="trust-title">Designed to do less, on purpose</h2>
          <p>
            The safest monitoring tool is one that can&apos;t change anything.
            These limits are built in, not configurable.
          </p>
        </div>
        <ul className="lp-limits">
          {limits.map((item) => (
            <li key={item.text}>
              <Icon icon={item.icon} size={20} strokeWidth={2} />
              {item.text}
            </li>
          ))}
        </ul>
        <div className="lp-cta">
          <div className="lp-mini" aria-hidden="true">
            <div>
              <span>Retained alerts</span>
              <b>7</b>
              <span className="lp-sev">4 medium</span>
            </div>
            <div>
              <span>Sensors in contact</span>
              <b>1 of 2</b>
              <span className="lp-gap-chip">1 gap</span>
            </div>
            <div className="wide">
              <b>Connection volume above the approved limit</b>
              <div className="lp-meter">
                <span />
                <i />
              </div>
            </div>
          </div>
          <div>
            <h2>Bring light to your device network</h2>
            <p>
              Open the synthetic lab and explore alerts, topology and
              investigations built from a real QNX 8.0 workload.
            </p>
            <a className="button dark large" href="#sign-in">
              Open the live lab <Icon icon={ArrowRight01Icon} size={20} />
            </a>
          </div>
        </div>
      </section>
    </>
  );
}

export function LandingFooter() {
  return (
    <footer className="lp-footer">
      <div className="lp-wrap">
        <div className="lp-footer-grid">
          <div>
            <LumenLogo size={30} />
            <p className="lp-footer-tag">
              Light on blind spots.
              <br />
              <span>Nothing installed.</span>
            </p>
          </div>
          <div>
            <h3>Product</h3>
            <ul>
              <li>
                <a href="#why">Why Lumen</a>
              </li>
              <li>
                <a href="#how">How it works</a>
              </li>
              <li>
                <a href="#qnx">QNX lab</a>
              </li>
            </ul>
          </div>
          <div>
            <h3>Trust</h3>
            <ul>
              <li>
                <Link href="/security">Security and boundaries</Link>
              </li>
              <li>
                <a href="#trust">Built-in limits</a>
              </li>
            </ul>
          </div>
          <div>
            <h3>Project</h3>
            <ul>
              <li>QNX Global Hackathon 2026</li>
              <li>Apache-2.0</li>
            </ul>
          </div>
        </div>
        <div className="lp-footer-base">
          <span>
            Lumen · synthetic lab metadata only · not a clinical or certified
            product
          </span>
          <span>Investigative signals, not confirmed compromise</span>
        </div>
      </div>
    </footer>
  );
}
