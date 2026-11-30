import type { CSSProperties } from "react";

/**
 * Lumen mark: a lens ring with an opening, a light point and a ray through the
 * opening ("light on blind spots"). Original artwork, decorative by default.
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
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M25.4 12.58A10 10 0 1 1 19.42 6.6"
        stroke="currentColor"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M16 16 26.5 5.5"
        stroke="var(--color-accent-indicator)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <circle cx="16" cy="16" r="3.4" fill="var(--color-accent-indicator)" />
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
