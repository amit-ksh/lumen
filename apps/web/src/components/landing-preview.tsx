"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { PauseIcon, PlayIcon } from "@hugeicons/core-free-icons";
import { Icon } from "./ui";

/** Fixed, fictional values. Nothing here is read from the API. */
const rows = [
  { id: "a", title: "Synthetic repeated connection failures", sev: "Medium" },
  { id: "b", title: "Synthetic sensor heartbeat gap", sev: "Low" },
  { id: "c", title: "Synthetic peer outside approved baseline", sev: "Medium" },
  { id: "d", title: "Synthetic port outside approved baseline", sev: "Medium" },
  { id: "e", title: "Synthetic clock skew suspected", sev: "Low" },
];

export function LandingPreview() {
  const figure = useRef<HTMLElement>(null);
  // The loop starts only when the person has no motion preference.
  const reduced = useSyncExternalStore(
    (notify) => {
      const query = window.matchMedia("(prefers-reduced-motion: reduce)");
      query.addEventListener("change", notify);
      return () => query.removeEventListener("change", notify);
    },
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    () => true,
  );
  const [choice, setChoice] = useState<boolean | null>(null);
  const paused = choice ?? reduced;
  const [inView, setInView] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const node = figure.current;
    if (!node || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) =>
      setInView(entry?.isIntersecting ?? false),
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (paused || !inView) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) setTick((value) => value + 1);
    }, 6000);
    return () => window.clearInterval(timer);
  }, [paused, inView]);

  const shown = [0, 1, 2].map(
    (offset) => rows[(tick + rows.length - offset) % rows.length]!,
  );
  const bars = [
    { label: "Resolved", h: 72, kind: "solid", chip: "8 · 100%" },
    { label: "Ambiguous", h: 100, kind: "stripe", chip: "0 · 0%" },
    { label: "Unknown", h: 100, kind: "stripe", chip: "0 · 0%" },
  ];
  return (
    <figure className="pv-figure" ref={figure} aria-label="Synthetic preview">
      <div className="pv" inert aria-hidden="true">
        <div className="pv-card pv-hero">
          <span className="pv-title">Retained alerts</span>
          <strong>{6 + Math.floor(tick / 5)}</strong>
          <span className="pv-chip-dark">Synthetic values</span>
        </div>
        <div className="pv-card pv-bars">
          <span className="pv-title">Retained event identity</span>
          <div className="pv-bar-row">
            {bars.map((bar, index) => (
              <div key={bar.label} className="pv-bar-col">
                <div className="pv-bar-track">
                  <span
                    className={"pv-bar " + bar.kind}
                    style={{
                      height: bar.h + "%",
                      animationDelay: 400 + index * 100 + "ms",
                    }}
                  >
                    <em>{bar.chip}</em>
                  </span>
                </div>
                <span className="pv-bar-label">{bar.label}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="pv-card pv-gauge">
          <span className="pv-title">Contact status</span>
          <svg viewBox="0 0 204 120" focusable="false">
            <defs>
              <pattern
                id="pv-stripe"
                width="6"
                height="6"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(45)"
              >
                <rect
                  width="6"
                  height="6"
                  style={{ fill: "var(--color-pattern-bg)" }}
                />
                <line
                  x1="0"
                  y1="0"
                  x2="0"
                  y2="6"
                  style={{ stroke: "var(--color-pattern-line)" }}
                  strokeWidth="1.6"
                />
              </pattern>
            </defs>
            <path
              d="M 22 104 A 80 80 0 0 1 182 104"
              pathLength={100}
              fill="none"
              stroke="url(#pv-stripe)"
              strokeWidth={24}
            />
            <path
              className="pv-arc"
              d="M 22 104 A 80 80 0 0 1 182 104"
              pathLength={100}
              fill="none"
              stroke="var(--color-chart-1)"
              strokeWidth={24}
              strokeLinecap="round"
              strokeDasharray="58 100"
            />
          </svg>
          <span className="pv-note">3 of 4 sensors with recent heartbeat</span>
        </div>
        <div className="pv-card pv-list">
          <span className="pv-title">Recently recorded alerts</span>
          <ul>
            {shown.map((row) => (
              <li key={row.id} className="pv-row">
                <strong>{row.title}</strong>
                <span className="pv-chips">
                  <span className="pv-pill">{row.sev} severity</span>
                  <span className="pv-pill">Evidence: high</span>
                  <span className="pv-pill">Identity: unknown</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div className="pv-card pv-beat">
          <span className="pv-title">Sensor heartbeat</span>
          <span className="pv-elapsed-row">
            <span className="pv-pulse-wrap">
              <i key={tick} className="pv-pulse" />
              <i className="pv-dot" />
            </span>
            <strong className="pv-elapsed">04:12</strong>
          </span>
          <span className="pv-note">Elapsed since the latest receipt</span>
          <span className="pv-note">
            Silence is a telemetry gap, not a safe state.
          </span>
        </div>
      </div>
      <figcaption>
        <span>
          Illustrative synthetic preview. Not live data, not your workspace.
        </span>
        <button
          type="button"
          className="preview-toggle"
          aria-pressed={paused}
          onClick={() => setChoice(!paused)}
        >
          <Icon
            icon={paused ? PlayIcon : PauseIcon}
            size={18}
            strokeWidth={2}
          />
          Pause preview
        </button>
      </figcaption>
    </figure>
  );
}
