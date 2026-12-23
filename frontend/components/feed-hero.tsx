import { ArrowRight, Bell, Sparkles } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { CategoryDot } from "@/components/category-dot";
import { HeroHeadline } from "@/components/hero/hero-headline";
import { HeroStats } from "@/components/hero/hero-stats";
import { HowItWorks } from "@/components/hero/how-it-works";
import { LivePipeline, type PipelineStory } from "@/components/hero/live-pipeline";
import { Magnetic } from "@/components/hero/magnetic";
import { timeAgo } from "@/lib/format";
import type { Category, Story } from "@/lib/types";

export interface FeedStats {
  sources: number;
  categories: number;
  /** Stories updated in the last 24 hours. */
  newToday: number;
  /** Newest story's update time, or null when there are none. */
  lastUpdated: string | null;
}

/** Turns ranked stories into the pipeline preview's input. */
export function pipelineStories(stories: Story[]): PipelineStory[] {
  return stories.map((story) => ({
    id: story.id,
    headline: story.headline,
    intro: story.intro,
    coverage: story.coverage_count,
    category: story.categories[0]
      ? { name: story.categories[0].name, color: story.categories[0].color }
      : null,
    reports: story.articles.slice(0, 3).map(({ source, headline }) => ({ source, headline })),
  }));
}

/** The front page: what this is, a live look at how it works, and today's numbers. */
export function FrontHero({
  date,
  stats,
  now,
  top,
  search,
}: {
  date: string;
  stats: FeedStats;
  now: Date;
  top: Story[];
  search: ReactNode;
}) {
  const preview = pipelineStories(top);
  return (
    <header className="relative">
      <div
        aria-hidden
        className="dot-grid pointer-events-none absolute inset-x-0 lg:-inset-x-6 -top-16 -z-10 h-[34rem]"
      />
      <div
        className={`grid grid-cols-1 items-center gap-x-12 gap-y-10 ${preview.length ? "lg:grid-cols-[1fr_27rem]" : ""}`}
      >
        <div className="min-w-0 animate-rise">
          <p className="eyebrow mb-4 flex items-center gap-2">
            <Sparkles aria-hidden className="size-3.5" strokeWidth={2} />
            {date}
          </p>
          <HeroHeadline text="Your news, already read." />
          <p className="mt-5 max-w-xl text-[1.1875rem] leading-relaxed text-muted">
            News Agent reads {stats.sources} sources for you, summarizes every article in a few
            lines, merges reports of the same event and puts what matters to you first.
          </p>
          <div className="mt-7 flex flex-wrap items-center gap-3">
            <Magnetic>
              <Link href="/chat" className="button button-primary">
                Ask your news
                <ArrowRight aria-hidden className="size-4" strokeWidth={2} />
              </Link>
            </Magnetic>
            <Link href="/watchlist" className="button">
              <Bell aria-hidden className="size-4" strokeWidth={1.75} />
              Get alerts
            </Link>
          </div>
          <div className="mt-6 max-w-sm">{search}</div>
        </div>
        {preview.length > 0 && (
          <div className="min-w-0 animate-rise [animation-delay:200ms]">
            <LivePipeline stories={preview} />
          </div>
        )}
      </div>

      <div className="mt-12">
        <HeroStats
          stats={[
            { label: "new in 24 hours", value: stats.newToday },
            { label: "sources", value: stats.sources },
            { label: "categories", value: stats.categories },
            {
              label: "last update",
              value: stats.lastUpdated ? timeAgo(stats.lastUpdated, now) : "—",
            },
          ]}
        />
      </div>

      <HowItWorks />
    </header>
  );
}

/** A category tab: its name, what belongs in it, and how much is there. */
export function CategoryHero({
  category,
  total,
  search,
}: {
  category: Category;
  total: number;
  search: ReactNode;
}) {
  return (
    <header className="animate-rise flex flex-wrap items-end justify-between gap-x-10 gap-y-6">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 flex items-center gap-2">
          <CategoryDot color={category.color} />
          Category · {total} {total === 1 ? "story" : "stories"}
        </p>
        <h1 className="text-display font-semibold">{category.name}</h1>
        {category.description && (
          <p className="mt-4 text-[1.1875rem] leading-relaxed text-muted">{category.description}</p>
        )}
      </div>
      <div className="w-full sm:w-80">{search}</div>
    </header>
  );
}

/** Search results: the query and the way back. */
export function SearchHero({
  q,
  total,
  scope,
  clearHref,
  search,
}: {
  q: string;
  total: number;
  scope?: string;
  clearHref: string;
  search: ReactNode;
}) {
  return (
    <header className="animate-rise flex flex-wrap items-end justify-between gap-x-10 gap-y-6">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3">Search{scope ? ` in ${scope}` : ""}</p>
        <h1 className="text-display font-semibold break-words">“{q}”</h1>
        <p className="mt-4 text-muted">
          {total} {total === 1 ? "story matches" : "stories match"}.{" "}
          <Link href={clearHref} className="link text-ink">
            Clear search
          </Link>
        </p>
      </div>
      <div className="w-full sm:w-80">{search}</div>
    </header>
  );
}
