import { ArrowLeft, ArrowUpRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CategoryDot } from "@/components/category-dot";
import { ApiDownNotice } from "@/components/notice";
import { Page } from "@/components/page";
import { RatingButtons } from "@/components/rating-buttons";
import { Timeline } from "@/components/timeline";
import { ApiError, getStory, getTimeline } from "@/lib/api";
import { feedUrl } from "@/lib/feed-url";
import { timeAgo } from "@/lib/format";

export const dynamic = "force-dynamic";

const TIME_ZONE = process.env.NEWS_TIME_ZONE ?? "Asia/Kathmandu";

type Props = PageProps<"/story/[id]">;

function storyId(raw: string): number | null {
  const id = Number(raw);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

async function load(id: number) {
  try {
    const story = await getStory(id);
    const timeline = story.thread_id === null ? null : await getTimeline(id);
    return { story, timeline, now: new Date() };
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const id = storyId((await params).id);
  if (id === null) return {};
  const story = await getStory(id).catch(() => null);
  return { title: story?.headline };
}

export default async function StoryPage({ params }: Props) {
  const id = storyId((await params).id);
  if (id === null) notFound();
  const data = await load(id);
  if (data instanceof ApiError) {
    if (data.status === 404) notFound();
    return (
      <Page>
        <ApiDownNotice message={data.message} />
      </Page>
    );
  }

  const { story, timeline, now } = data;
  const lead = story.articles.find(({ url }) => url === story.url) ?? story.articles[0];
  return (
    <Page>
      <Link
        href="/"
        className="-ml-1 inline-flex min-h-10 items-center gap-1.5 text-caption font-medium text-muted transition-colors duration-150 hover:text-ink"
      >
        <ArrowLeft aria-hidden className="size-4" strokeWidth={1.75} />
        All stories
      </Link>

      <article className="animate-rise mt-6">
        <p className="eyebrow flex flex-wrap items-center gap-x-3 gap-y-1">
          {story.categories.map(({ id, slug, name, color }) => (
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
            Updated {timeAgo(story.last_updated, now)}
          </time>
        </p>
        <h1 className="mt-3 text-display font-semibold">{story.headline}</h1>
        <p className="mt-5 text-[1.1875rem] leading-relaxed">{story.intro}</p>

        <div className="mt-7 flex flex-wrap items-center gap-3">
          <a
            href={story.url}
            target="_blank"
            rel="noopener noreferrer"
            className="button button-primary"
          >
            Read at {lead?.source ?? "the source"}
            <ArrowUpRight aria-hidden className="size-4" strokeWidth={2} />
          </a>
          <RatingButtons storyId={story.id} headline={story.headline} rating={story.rating} />
        </div>

        <section aria-labelledby="sources" className="mt-14 border-t border-ink pt-5">
          <h2 id="sources" className="eyebrow text-ink">
            {story.coverage_count === 1 ? "Source" : `${story.coverage_count} sources`}
          </h2>
          <ul className="mt-2 divide-y divide-line">
            {story.articles.map(({ id, url, headline, source, published_at }) => (
              <li key={id} className="py-4">
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="link-quiet inline-flex items-start gap-1 font-medium"
                >
                  {headline}
                  <ArrowUpRight
                    aria-hidden
                    className="mt-1 size-3.5 shrink-0 text-muted"
                    strokeWidth={1.75}
                  />
                </a>
                <p className="text-caption text-muted">
                  {source} · {timeAgo(published_at, now)}
                </p>
              </li>
            ))}
          </ul>
        </section>
      </article>

      {timeline && timeline.entries.length > 1 && (
        <Timeline timeline={timeline} current={story.id} timeZone={TIME_ZONE} />
      )}
    </Page>
  );
}
