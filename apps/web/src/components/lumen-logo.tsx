import type { CSSProperties } from "react";

/**
 * Lumen mark: a light back square offset behind a solid pink front square on one grid,
 * with a four-point spark cut out of the front ("light on blind spots"). Decorative.
 */
export function LumenMark({
  size = 32,
  className,
}: {
  size?: number;
  className?: string;
}) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 36 36"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id="lumen-mark-front" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#f472b6" />
          <stop offset="1" stopColor="#be185d" />
        </linearGradient>
        <linearGradient id="lumen-mark-back" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fbcfe8" />
          <stop offset="1" stopColor="#c4b5fd" />
        </linearGradient>
      </defs>
      <rect
        x="2"
        y="11"
        width="21"
        height="21"
        rx="3"
        fill="url(#lumen-mark-back)"
      />
      <rect
        x="11"
        y="3"
        width="22"
        height="22"
        rx="3"
        fill="url(#lumen-mark-front)"
        opacity="0.94"
      />
      <path
        d="M22 7.2 23.9 12.1 28.8 14 23.9 15.9 22 20.8 20.1 15.9 15.2 14 20.1 12.1Z"
        fill="#fff"
      />
    </svg>
  );
}

export function LumenLogo({
  size = 32,
  wordmark = true,
  className,
}: {
  size?: number;
  wordmark?: boolean;
  className?: string;
}) {
  return (
    <span
      className={className ? `lumen-logo ${className}` : "lumen-logo"}
      style={{ "--logo-size": `${size}px` } as CSSProperties}
    >
      <LumenMark size={size} />
      {wordmark ? <strong className="lumen-wordmark">Lumen</strong> : null}
    </span>
  );
}
