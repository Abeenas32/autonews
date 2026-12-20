import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CategoryTabs } from "@/components/category-tabs";
import { ApiDownNotice, Command, Notice } from "@/components/notice";
import { ResortNotice } from "@/components/resort-notice";
import { SiteHeader } from "@/components/site-header";
import { StoryCard } from "@/components/story";
import { ApiError, getCategories, getResortStatus, getStories, getTopStories } from "@/lib/api";
import { sheetColor } from "@/lib/color";
import { feedUrl, parseFeedParams } from "@/lib/feed-url";
import { groupByDay } from "@/lib/format";

const PAGE_SIZE = 30;
const TIME_ZONE = process.env.NEWS_TIME_ZONE ?? "Asia/Kathmandu";

type Props = PageProps<"/">;

/** The personal section belongs on the front page only, not in a tab or a search. */
const isFrontPage = (category?: string, q?: string, page = 1) => !category && !q && page === 1;

async function load(category: string | undefined, q: string | undefined, page: number) {
  try {
    const [categories, status, stories, top] = await Promise.all([
      getCategories(),
      getResortStatus(),
      getStories({
        category,
        q,
        timeZone: TIME_ZONE,
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      }),
      isFrontPage(category, q, page) ? getTopStories() : [],
    ]);
    return { categories, status, stories, top, now: new Date() };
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

export default async function FeedPage({ searchParams }: Props) {
  const { category, q, page } = parseFeedParams(await searchParams);
  const data = await load(category, q, page);

  if (data instanceof ApiError) {
    if (data.status === 404) notFound();
    return (
      <>
        <SiteHeader />
        <main className="rounded-lg bg-sheet px-4 sm:px-8">
          <ApiDownNotice message={data.message} />
        </main>
      </>
    );
  }

  const { status, stories, top, now } = data;
  const categories = data.categories.filter(({ enabled }) => enabled);
  const name = data.categories.find(({ slug }) => slug === category)?.name;
  const shownOnTop = new Set(top.map(({ id }) => id));
  const rest = stories.items.filter(({ id }) => !shownOnTop.has(id));
  const groups = groupByDay(rest, now, TIME_ZONE);
  const hasOlder = page * PAGE_SIZE < stories.total;

  return (
    <>
      <SiteHeader>
        <form action="/" role="search" className="order-last flex w-full gap-2 sm:order-none sm:w-auto sm:flex-1">
          {category && <input type="hidden" name="category" value={category} />}
          <input
            key={q}
            type="search"
            name="q"
            defaultValue={q}
            maxLength={200}
            aria-label={name ? `Search in ${name}` : "Search all stories"}
            placeholder={name ? `Search in ${name}` : "Search all stories"}
            className="field min-w-0 flex-1 sm:max-w-sm"
          />
          <button className="button">Search</button>
        </form>
      </SiteHeader>

      <ResortNotice status={status} />
      <CategoryTabs categories={categories} active={category} q={q} />

      <main
        className="rounded-lg border-t-[6px] bg-sheet px-4 pt-2 pb-6 sm:px-8"
        style={{ borderColor: sheetColor(data.categories, category) }}
      >
        <h1 className="sr-only">{name ?? "All stories"}</h1>
        {q && (
          <p className="flex flex-wrap gap-x-4 pt-4">
            <span>
              {stories.total} {stories.total === 1 ? "story" : "stories"} matching “{q}”
              {name && ` in ${name}`}
            </span>
            <Link href={feedUrl({ category })} className="underline underline-offset-4">
              Clear search
            </Link>
          </p>
        )}

        {top.length > 0 && (
          <section aria-labelledby="top" className="border-b-2 border-ink pt-4 pb-1">
            <h2 id="top" className="font-medium text-muted">
              Top {top.length} for you
            </h2>
            <div className="divide-y divide-line">
              {top.map((story, index) => (
                <StoryCard key={story.id} story={story} now={now} lead={index === 0} />
              ))}
            </div>
          </section>
        )}

        {groups.map(({ label, stories }, groupIndex) => (
          <section key={label} aria-labelledby={`day-${groupIndex}`} className="pt-4">
            <h2 id={`day-${groupIndex}`} className="font-medium text-muted">
              {label}
            </h2>
            <div className="divide-y divide-line">
              {stories.map((story) => (
                <StoryCard key={story.id} story={story} now={now} activeCategory={category} />
              ))}
            </div>
          </section>
        ))}

        {stories.items.length === 0 && !q && (
          <EmptyFeed name={name} page={page} category={category} />
        )}

        {(page > 1 || hasOlder) && (
          <nav aria-label="Pages" className="flex justify-between gap-4 border-t border-line pt-5">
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
      </main>
    </>
  );
}

function EmptyFeed({ name, page, category }: { name?: string; page: number; category?: string }) {
  if (page > 1) {
    return (
      <Notice title="No more stories">
        <Link href={feedUrl({ category })} className="underline underline-offset-4">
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
          <Link href="/categories" className="underline underline-offset-4">
            Edit categories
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
