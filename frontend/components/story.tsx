import Link from "next/link";

import { DEFAULT_COLOR } from "@/lib/color";
import { feedUrl } from "@/lib/feed-url";
import { timeAgo } from "@/lib/format";
import type { Article } from "@/lib/types";

interface Props {
  article: Article;
  now: Date;
  /** The open category, which needs no label on its own page. */
  activeCategory?: string;
  lead?: boolean;
}

export function Story({ article, now, activeCategory, lead = false }: Props) {
  const categories = article.categories.filter(({ slug }) => slug !== activeCategory);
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
          href={article.url}
          target="_blank"
          rel="noopener noreferrer"
          className="decoration-2 underline-offset-4 hover:underline"
        >
          {article.headline}
        </a>
      </h3>
      <p className={`mt-1.5 max-w-[68ch] ${lead ? "text-lg" : ""}`}>{article.intro}</p>
      <footer className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[0.9375rem] text-muted">
        <span className="font-medium">{article.source.name}</span>
        <time dateTime={article.published_at}>{timeAgo(article.published_at, now)}</time>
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
      </footer>
    </article>
  );
}
