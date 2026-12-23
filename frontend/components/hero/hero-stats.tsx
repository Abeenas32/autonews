"use client";

import CountUp from "@/components/effects/CountUp";

export interface HeroStat {
  label: string;
  /** A number counts up; text is shown as it is. */
  value: number | string;
}

/** Today's figures; numbers count up when they come into view. */
export function HeroStats({ stats }: { stats: HeroStat[] }) {
  return (
    <dl className="grid grid-cols-2 gap-y-6 border-y border-line py-6 sm:grid-cols-4">
      {stats.map(({ label, value }) => (
        // Label first for screen readers, value first on screen.
        <div
          key={label}
          className="flex flex-col-reverse border-l border-line pl-4 max-sm:[&:nth-child(odd)]:border-l-0 max-sm:[&:nth-child(odd)]:pl-0 sm:first:border-l-0 sm:first:pl-0"
        >
          <dt className="mt-1 text-caption text-muted">{label}</dt>
          <dd className="text-title font-semibold tabular-nums">
            {typeof value === "number" ? (
              <CountUp to={value} duration={1.2} separator="," trigger="view" />
            ) : (
              value
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
