import type { ReactNode } from "react";

export type Stat = {
  label: string;
  value: number;
  /** Kept for callers; the strip shows the label and count only. */
  note?: string;
  hero?: boolean;
};

/**
 * Compact counts derived only from the page of records already loaded.
 * Never a trend, a total across pages or a statement about coverage.
 */
export function StatStrip({
  label,
  stats,
}: {
  label: string;
  stats: readonly Stat[];
}): ReactNode {
  return (
    <section className="stat-strip" aria-label={label}>
      {stats.map((stat) => (
        <div
          key={stat.label}
          className={"mini-stat" + (stat.hero ? " hero" : "")}
        >
          <span className="mini-stat-label">{stat.label}</span>
          <strong className="mini-stat-value">{stat.value}</strong>
        </div>
      ))}
    </section>
  );
}

export function tally<T>(
  items: readonly T[],
  match: (item: T) => boolean,
): number {
  return items.filter(match).length;
}
