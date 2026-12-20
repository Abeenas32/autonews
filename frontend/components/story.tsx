import Link from "next/link";

import { RatingButtons } from "@/components/rating-buttons";
import { DEFAULT_COLOR } from "@/lib/color";
import { feedUrl } from "@/lib/feed-url";
import { timeAgo } from "@/lib/format";
import type { Story } from "@/lib/types";

interface Props {
  story: Story;
  now: Date;
  /** The open category, which needs no label on its own page. */
  activeCategory?: string;
  lead?: boolean;
}

export function StoryCard({ story, now, activeCategory, lead = false }: Props) {
  const categories = story.categories.filter(({ slug }) => slug !== activeCategory);
  return (
    <article className="py-5">
      <h3
        className={
          lead
            ? "text-3xl leading-[1.12] font-semibold sm:text-4xl"
            : "text-xl leading-snug font-semibold"
        }
      >
        <a
          href={story.url}
          target="_blank"
          rel="noopener noreferrer"
          className="decoration-2 underline-offset-4 hover:underline"
        >
          {story.headline}
        </a>
      </h3>
      <p className={`mt-1.5 max-w-[68ch] ${lead ? "text-lg" : ""}`}>{story.intro}</p>
      <footer className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[0.9375rem] text-muted">
        {story.coverage_count === 1 && (
          <span className="font-medium">{story.articles[0]?.source}</span>
        )}
        <time dateTime={story.last_updated}>{timeAgo(story.last_updated, now)}</time>
        {categories.map(({ id, slug, name, color }) => (
          <Link
            key={id}
            href={feedUrl({ category: slug })}
            className="flex items-center gap-1.5 hover:text-ink hover:underline"
          >
            <span
              aria-hidden
              className="h-2.5 w-3.5 rounded-t-[3px]"
              style={{ background: color ?? DEFAULT_COLOR }}
            />
            {name}
          </Link>
        ))}
        <RatingButtons storyId={story.id} headline={story.headline} rating={story.rating} />
      </footer>
      {story.coverage_count > 1 && (
        <details className="mt-2 text-[0.9375rem]">
          <summary className="w-fit cursor-pointer font-medium">
            Covered by {story.coverage_count} sources
          </summary>
          <ul className="mt-2 space-y-2 border-l-2 border-line pl-4">
            {story.articles.map(({ id, url, headline, source, published_at }) => (
              <li key={id}>
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline-offset-4 hover:underline"
                >
                  {headline}
                </a>
                <p className="text-muted">
                  {source}, {timeAgo(published_at, now)}
                </p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  );
}
