import type { CSSProperties } from "react";

/**
 * A small floating collage of fictional preview cards for the first viewport.
 * It is decorative: inert, hidden from assistive technology and holds only
 * fixed, invented values. The visible caption says so.
 */
export function LandingCollage() {
  return (
    <div className="collage-wrap hero-in" style={{ "--g": 3 } as CSSProperties}>
      <div className="collage" inert aria-hidden="true">
        <div
          className="collage-card collage-alert"
          style={{ "--c": 0 } as CSSProperties}
        >
          <span className="collage-title">Retained alerts</span>
          <strong>6</strong>
          <span className="collage-chip">3 medium · 3 low severity</span>
        </div>
        <div
          className="collage-card collage-gauge"
          style={{ "--c": 1 } as CSSProperties}
        >
          <span className="collage-title">Contact status</span>
          <svg viewBox="0 0 120 70" focusable="false">
            <defs>
              <pattern
                id="collage-stripe"
                width="5"
                height="5"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(45)"
              >
                <rect
                  width="5"
                  height="5"
                  style={{ fill: "var(--color-pattern-bg)" }}
                />
                <line
                  x1="0"
                  y1="0"
                  x2="0"
                  y2="5"
                  style={{ stroke: "var(--color-pattern-line)" }}
                  strokeWidth="1.4"
                />
              </pattern>
            </defs>
            <path
              d="M 12 62 A 48 48 0 0 1 108 62"
              pathLength={100}
              fill="none"
              stroke="url(#collage-stripe)"
              strokeWidth={14}
            />
            <path
              d="M 12 62 A 48 48 0 0 1 108 62"
              pathLength={100}
              fill="none"
              stroke="var(--color-chart-1)"
              strokeWidth={14}
              strokeLinecap="round"
              strokeDasharray="58 100"
            />
          </svg>
          <span className="collage-note">3 of 4 sensors recent</span>
        </div>
        <div
          className="collage-card collage-beat"
          style={{ "--c": 2 } as CSSProperties}
        >
          <span className="collage-title">Sensor heartbeat</span>
          <strong>04:12</strong>
          <span className="collage-note">elapsed since receipt</span>
        </div>
      </div>
      <p className="collage-caption">Fictional values, not live data.</p>
    </div>
  );
}
