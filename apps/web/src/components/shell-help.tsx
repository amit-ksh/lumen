"use client";

import "../app/help.css";
import { useEffect, useRef, useState } from "react";
import {
  AlertCircleIcon,
  Briefcase01Icon,
  DashboardSquare01Icon,
  HelpCircleIcon,
  NetworkIcon,
  Settings01Icon,
} from "@hugeicons/core-free-icons";
import { Icon } from "./ui";

type Target = "overview" | "alerts" | "incidents" | "topology";
const TOUR_KEY = "lumen-tour-done";

function tourSeen(): boolean {
  try {
    return localStorage.getItem(TOUR_KEY) === "1";
  } catch {
    // Storage blocked: do not nag on every load.
    return true;
  }
}
function markTourSeen() {
  try {
    localStorage.setItem(TOUR_KEY, "1");
  } catch {
    /* Per-browser convenience only. */
  }
}

const steps = [
  {
    icon: DashboardSquare01Icon,
    title: "Overview",
    text: "Start here. Counts of retained alerts, human investigations, devices and sensor contact, refreshed every 60 seconds unless you pause it. Sensor contact is a heartbeat. It is not proof of capture coverage.",
  },
  {
    icon: AlertCircleIcon,
    title: "Alerts",
    text: "Investigative signals from deterministic, versioned rules. Open one to see the rule, the recorded evidence and three separate labels: severity, evidence confidence and identity confidence.",
  },
  {
    icon: Briefcase01Icon,
    title: "Incidents",
    text: "Where people record a decision: notes, status and assignment, with a timeline of everything recorded. Any investigation can be exported as a printable report.",
  },
  {
    icon: NetworkIcon,
    title: "Topology",
    text: "Sensors, capture segments and devices on one map with retained alert counts. A sensor that has gone quiet shows as a telemetry gap, which is a visibility question and not a verdict.",
  },
  {
    icon: Settings01Icon,
    title: "Settings",
    text: "Administrators manage retention, sign-in and workspace policy here. Other roles do not see this page.",
  },
];

const shortcuts: [string, string][] = [
  ["?", "Open this help"],
  ["Ctrl K", "Go to page"],
  ["g then o", "Go to Overview"],
  ["g then a", "Go to Alerts"],
  ["g then i", "Go to Incidents"],
  ["g then t", "Go to Topology"],
  ["Esc", "Close a dialog"],
];

function isTyping(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) ||
    target.closest("[contenteditable='true']") !== null
  );
}

export function ShellHelp({ go }: { go: (view: Target) => void }) {
  const help = useRef<HTMLDialogElement>(null);
  const tour = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [step, setStep] = useState(0);
  const goRef = useRef(go);
  useEffect(() => {
    goRef.current = go;
  });
  function startTour() {
    help.current?.close();
    setStep(0);
    if (!tour.current?.open) tour.current?.showModal();
  }
  // First sign-in in this browser. Automated browsers skip the auto-open.
  useEffect(() => {
    if (navigator.webdriver || tourSeen()) return;
    const timer = window.setTimeout(() => {
      if (!document.querySelector("dialog[open]")) {
        setStep(0);
        tour.current?.showModal();
      }
    }, 800);
    return () => window.clearTimeout(timer);
  }, []);
  useEffect(() => {
    let pending = false;
    let timer = 0;
    function onKey(event: KeyboardEvent) {
      if (
        event.ctrlKey ||
        event.metaKey ||
        event.altKey ||
        event.defaultPrevented ||
        isTyping(event.target) ||
        document.querySelector("dialog[open]")
      )
        return;
      if (event.key === "?") {
        event.preventDefault();
        help.current?.showModal();
        return;
      }
      if (pending) {
        pending = false;
        window.clearTimeout(timer);
        const target = (
          {
            o: "overview",
            a: "alerts",
            i: "incidents",
            t: "topology",
          } as Record<string, Target>
        )[event.key.toLowerCase()];
        if (target) {
          event.preventDefault();
          goRef.current(target);
        }
        return;
      }
      if (event.key === "g") {
        pending = true;
        timer = window.setTimeout(() => (pending = false), 1200);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.clearTimeout(timer);
    };
  }, []);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [step]);
  const last = step === steps.length - 1;
  const current = steps[step]!;
  return (
    <>
      <button
        type="button"
        className="icon-button"
        aria-label="Help and keyboard shortcuts"
        title="Help and keyboard shortcuts (?)"
        aria-keyshortcuts="?"
        onClick={() => help.current?.showModal()}
      >
        <Icon icon={HelpCircleIcon} size={21} strokeWidth={2} />
      </button>
      <dialog
        ref={help}
        className="help-dialog"
        aria-labelledby="help-title"
        onClick={(event) => {
          if (event.target === help.current) help.current?.close();
        }}
      >
        <h2 id="help-title">Keyboard shortcuts</h2>
        <p className="small muted">
          Shortcuts never fire while you are typing in a field.
        </p>
        <ul className="shortcut-list">
          {shortcuts.map(([keys, label]) => (
            <li key={keys}>
              <span className="keys">
                {keys.split(" ").map((part, index) =>
                  part === "then" ? (
                    <span key={index} className="muted">
                      {" then "}
                    </span>
                  ) : (
                    <kbd key={index}>{part}</kbd>
                  ),
                )}
              </span>
              <span className="shortcut-label">{label}</span>
            </li>
          ))}
        </ul>
        <div className="help-actions">
          <button
            type="button"
            className="button secondary"
            onClick={startTour}
          >
            Replay the tour
          </button>
          <button
            type="button"
            className="button"
            onClick={() => help.current?.close()}
          >
            Close
          </button>
        </div>
      </dialog>
      <dialog
        ref={tour}
        className="help-dialog tour-dialog"
        aria-labelledby="tour-title"
        onClose={markTourSeen}
        onClick={(event) => {
          if (event.target === tour.current) tour.current?.close();
        }}
      >
        <p className="small muted" aria-live="polite">
          Step {step + 1} of {steps.length}
        </p>
        <div className="tour-step">
          <span className="tour-icon" aria-hidden="true">
            <Icon icon={current.icon} size={30} />
          </span>
          <div>
            <h2 id="tour-title" ref={heading} tabIndex={-1}>
              {current.title}
            </h2>
            <p>{current.text}</p>
          </div>
        </div>
        <div className="tour-dots" aria-hidden="true">
          {steps.map((item, index) => (
            <span key={item.title} className={index === step ? "on" : ""} />
          ))}
        </div>
        <div className="help-actions">
          <button
            type="button"
            className="button quiet-plain"
            onClick={() => tour.current?.close()}
          >
            Skip tour
          </button>
          {step > 0 && (
            <button
              type="button"
              className="button secondary"
              onClick={() => setStep(step - 1)}
            >
              Back
            </button>
          )}
          <button
            type="button"
            className="button"
            onClick={() => {
              if (last) tour.current?.close();
              else setStep(step + 1);
            }}
          >
            {last ? "Done" : "Next"}
          </button>
        </div>
      </dialog>
    </>
  );
}
