import { Search } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CategoryTabs } from "@/components/category-tabs";
import { CategoryHero, FrontHero, SearchHero } from "@/components/feed-hero";
import { ApiDownNotice, Command, Notice } from "@/components/notice";
import { Page } from "@/components/page";
import { ResortNotice } from "@/components/resort-notice";
import { StoryCard } from "@/components/story";
import {
  ApiError,
  getCategories,
  getResortStatus,
  getSources,
  getStories,
  getTopStories,
} from "@/lib/api";
import { feedUrl, parseFeedParams } from "@/lib/feed-url";
import { groupByDay } from "@/lib/format";

const PAGE_SIZE = 30;
const TIME_ZONE = process.env.NEWS_TIME_ZONE ?? "Asia/Kathmandu";

type Props = PageProps<"/">;

/** The personal section belongs on the front page only, not in a tab or a search. */
const isFrontPage = (category?: string, q?: string, page = 1) => !category && !q && page === 1;

async function load(category: string | undefined, q: string | undefined, page: number) {
  const front = isFrontPage(category, q, page);
  try {
    const [categories, status, stories, top, sources, recent] = await Promise.all([
      getCategories(),
      getResortStatus(),
      getStories({
        category,
        q,
        timeZone: TIME_ZONE,
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      }),
      front ? getTopStories() : [],
      front ? getSources() : [],
      // Only the count matters: limit 1 keeps the answer small.
      front ? getStories({ timeZone: TIME_ZONE, limit: 1, offset: 0, days: 1 }) : null,
    ]);
    return { categories, status, stories, top, sources, recent, now: new Date() };
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { category, q } = parseFeedParams(await searchParams);
  if (q) return { title: `Search: ${q}` };
  if (!category) return {};
  const categories = await getCategories().catch(() => []);
  return { title: categories.find(({ slug }) => slug === category)?.name };
}

function today(now: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: TIME_ZONE,
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(now);
}

export default async function FeedPage({ searchParams }: Props) {
  const { category, q, page } = parseFeedParams(await searchParams);
  const data = await load(category, q, page);

  if (data instanceof ApiError) {
    if (data.status === 404) notFound();
    return (
      <Page current="/" width="page">
        <ApiDownNotice message={data.message} />
      </Page>
    );
  }

  const { status, stories, top, now } = data;
  const categories = data.categories.filter(({ enabled }) => enabled);
  const active = data.categories.find(({ slug }) => slug === category);
  const name = active?.name;
  const shownOnTop = new Set(top.map(({ id }) => id));
  const rest = stories.items.filter(({ id }) => !shownOnTop.has(id));
  const groups = groupByDay(rest, now, TIME_ZONE);
  const hasOlder = page * PAGE_SIZE < stories.total;
  const [lead, ...others] = top;
  const search = (
    <form action="/" role="search" className="relative">
      {category && <input type="hidden" name="category" value={category} />}
      <Search
        aria-hidden
        className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted"
        strokeWidth={1.75}
      />
      <input
        key={q}
        type="search"
        name="q"
        defaultValue={q}
        maxLength={200}
        aria-label={name ? `Search in ${name}` : "Search all stories"}
        placeholder={name ? `Search in ${name}` : "Search all stories"}
        className="field rounded-full pl-10"
      />
    </form>
  );

  return (
    <Page current="/" width="page">
      <ResortNotice status={status} />

      {q ? (
        <SearchHero
          q={q}
          total={stories.total}
          scope={name}
          clearHref={feedUrl({ category })}
          search={search}
        />
      ) : active ? (
        <CategoryHero category={active} total={stories.total} search={search} />
      ) : (
        <FrontHero
          date={today(now)}
          top={top}
          now={now}
          search={search}
          stats={{
            sources: data.sources.filter(({ enabled }) => enabled).length,
            categories: categories.length,
            newToday: data.recent?.total ?? 0,
            lastUpdated: data.recent?.items[0]?.last_updated ?? top[0]?.last_updated ?? null,
          }}
        />
      )}

      <div className="mt-10">
        <CategoryTabs categories={categories} active={category} q={q} />
      </div>

      {lead && (
        <section aria-labelledby="top" className="mt-10 border-t border-ink pt-5">
          <h2 id="top" className="eyebrow text-ink">
            Top {top.length} for you
          </h2>
          <StoryCard story={lead} now={now} lead />
          {others.length > 0 && (
            <div className="grid border-t border-line md:grid-cols-2 md:gap-x-12">
              {others.map((story, index) => (
                <div key={story.id} className="border-b border-line last:border-b-0">
                  <StoryCard story={story} now={now} index={index + 1} />
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {groups.map(({ label, stories }, groupIndex) => (
        <section
          key={label}
          aria-labelledby={`day-${groupIndex}`}
          className="mt-12 border-t border-ink pt-5"
        >
          <h2 id={`day-${groupIndex}`} className="eyebrow text-ink">
            {label}
          </h2>
          <div className="divide-y divide-line">
            {stories.map((story, index) => (
              <StoryCard
                key={story.id}
                story={story}
                now={now}
                activeCategory={category}
                index={index}
              />
            ))}
          </div>
        </section>
      ))}

      {stories.items.length === 0 && !q && (
        <EmptyFeed name={name} page={page} category={category} />
      )}

      {(page > 1 || hasOlder) && (
        <nav
          aria-label="Pages"
          className="mt-12 flex justify-between gap-4 border-t border-line pt-6"
        >
          {page > 1 ? (
            <Link href={feedUrl({ category, q, page: page - 1 })} className="button">
              Newer stories
            </Link>
          ) : (
            <span />
          )}
          {hasOlder && (
            <Link href={feedUrl({ category, q, page: page + 1 })} className="button">
              Older stories
            </Link>
          )}
        </nav>
      )}
    </Page>
  );
}

function EmptyFeed({ name, page, category }: { name?: string; page: number; category?: string }) {
  if (page > 1) {
    return (
      <Notice title="No more stories">
        <Link href={feedUrl({ category })} className="link text-ink">
          Back to the newest stories
        </Link>
      </Notice>
    );
  }
  if (name) {
    return (
      <Notice title={`No ${name} stories yet`}>
        <p>
          New stories are sorted here when they are collected. If you expected some already, add a
          clearer description or more keywords under{" "}
          <Link href="/categories" className="link text-ink">
            Categories
          </Link>
          .
        </p>
      </Notice>
    );
  }
  return (
    <Notice title="No stories yet">
      <p>To collect and summarize the news, run this in the backend folder:</p>
      <Command>python -m app.pipeline.run_pipeline</Command>
    </Notice>
  );
}
