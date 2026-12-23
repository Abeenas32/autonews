import { ArrowUpRight, History } from "lucide-react";
import Link from "next/link";
import type { CSSProperties } from "react";

import { CategoryDot } from "@/components/category-dot";
import { RatingButtons } from "@/components/rating-buttons";
import { feedUrl } from "@/lib/feed-url";
import { timeAgo } from "@/lib/format";
import type { Story } from "@/lib/types";

interface Props {
  story: Story;
  now: Date;
  /** The open category, which needs no label on its own page. */
  activeCategory?: string;
  lead?: boolean;
  /** Position in its list, for the entrance stagger. */
  index?: number;
}

export function StoryCard({ story, now, activeCategory, lead = false, index = 0 }: Props) {
  const categories = story.categories.filter(({ slug }) => slug !== activeCategory);
  const single = story.coverage_count === 1;
  return (
    <article className="stagger py-7 first:pt-2" style={{ "--i": index } as CSSProperties}>
      <p className="eyebrow flex flex-wrap items-center gap-x-3 gap-y-1">
        {categories.map(({ id, slug, name, color }) => (
          <Link
            key={id}
            href={feedUrl({ category: slug })}
            className="flex items-center gap-1.5 transition-colors duration-150 hover:text-ink"
          >
            <CategoryDot color={color} />
            {name}
          </Link>
        ))}
        <time dateTime={story.last_updated} className="font-medium normal-case tracking-normal">
          {timeAgo(story.last_updated, now)}
        </time>
      </p>

      <h3 className={`mt-2.5 font-semibold ${lead ? "text-display" : "text-headline"}`}>
        <a href={story.url} target="_blank" rel="noopener noreferrer" className="link-quiet">
          {story.headline}
        </a>
      </h3>
      <p className={`mt-2 max-w-[65ch] ${lead ? "text-[1.1875rem] leading-relaxed" : ""}`}>
        {story.intro}
      </p>

      {/* One row: who reported it, the timeline link and the rating. Opening the
          source list makes it a full-width row, so the rest wraps below it. */}
      <footer className="mt-2 flex flex-wrap items-center gap-x-4 text-caption text-muted">
        {single ? (
          <span className="font-medium text-ink">{story.articles[0]?.source}</span>
        ) : (
          <details className="group open:basis-full">
            <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-1.5 font-medium text-ink [&::-webkit-details-marker]:hidden">
              Covered by {story.coverage_count} sources
              <span
                aria-hidden
                className="text-muted transition-transform duration-250 ease-out group-open:rotate-90"
              >
                ›
              </span>
            </summary>
            <ul className="animate-fade mt-1 mb-2 space-y-3 border-l border-line pl-4">
              {story.articles.map(({ id, url, headline, source, published_at }) => (
                <li key={id}>
                  <a
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link-quiet inline-flex items-start gap-1 text-body text-ink"
                  >
                    {headline}
                    <ArrowUpRight
                      aria-hidden
                      className="mt-1 size-3.5 shrink-0 text-muted"
                      strokeWidth={1.75}
                    />
                  </a>
                  <p className="text-muted">
                    {source} · {timeAgo(published_at, now)}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        )}
        {story.thread_id !== null && (
          <Link
            href={`/story/${story.id}`}
            className="flex min-h-11 items-center gap-1.5 font-medium text-ink transition-opacity duration-150 hover:opacity-70"
          >
            <History aria-hidden className="size-4" strokeWidth={1.75} />
            Timeline
          </Link>
        )}
        <RatingButtons storyId={story.id} headline={story.headline} rating={story.rating} />
      </footer>
    </article>
  );
}
