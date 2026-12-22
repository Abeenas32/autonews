import Link from "next/link";
import type { CSSProperties } from "react";

import type { Timeline as TimelineData } from "@/lib/types";

const DAY = 86_400_000;

function dateLabel(iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    weekday: "short",
    day: "numeric",
    month: "short",
  }).format(new Date(iso));
}

/** "Day 1" is the first chapter; later ones count whole days elapsed since it. */
export function dayNumber(first: string, date: string): number {
  return Math.floor((new Date(date).getTime() - new Date(first).getTime()) / DAY) + 1;
}

interface Props {
  timeline: TimelineData;
  /** The story the reader came from: marked, not linked. */
  current: number;
  timeZone: string;
}

export function Timeline({ timeline, current, timeZone }: Props) {
  const first = timeline.entries[0]?.date ?? "";
  return (
    <section aria-labelledby="timeline" className="mt-16 border-t border-ink pt-5">
      <p className="eyebrow text-ink">Timeline</p>
      <h2 id="timeline" className="mt-2 text-headline font-semibold">
        {timeline.title}
      </h2>
      <ol className="mt-8">
        {timeline.entries.map((entry, index) => {
          const isCurrent = entry.story_id === current;
          const last = index === timeline.entries.length - 1;
          return (
            <li
              key={entry.story_id}
              aria-current={isCurrent ? "step" : undefined}
              className="stagger relative grid grid-cols-[1.25rem_1fr] gap-x-4 pb-9 last:pb-0"
              style={{ "--i": index } as CSSProperties}
            >
              {/* The line between chapters, then the chapter's marker. */}
              {!last && (
                <span
                  aria-hidden
                  className="absolute top-3 bottom-0 left-[0.5625rem] w-px bg-line"
                />
              )}
              <span
                aria-hidden
                className={`relative mt-1.5 size-[1.125rem] rounded-full border-2 ${
                  isCurrent ? "border-ink bg-ink" : "border-line-strong bg-surface"
                }`}
              />
              <div>
                <p className="eyebrow">
                  <span className="text-ink">Day {dayNumber(first, entry.date)}</span>
                  <span aria-hidden> · </span>
                  <time dateTime={entry.date}>{dateLabel(entry.date, timeZone)}</time>
                </p>
                <h3 className="mt-1.5 text-[1.0625rem] leading-snug font-semibold">
                  {isCurrent ? (
                    entry.headline
                  ) : (
                    <Link href={`/story/${entry.story_id}`} className="link-quiet">
                      {entry.headline}
                    </Link>
                  )}
                </h3>
                <p className="mt-1 text-muted">{entry.text}</p>
                {entry.coverage_count > 1 && (
                  <p className="mt-1 text-caption text-muted">{entry.coverage_count} sources</p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
