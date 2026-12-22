"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { CategoryDot } from "@/components/category-dot";
import { feedUrl } from "@/lib/feed-url";
import type { CategoryBrief } from "@/lib/types";

interface Props {
  categories: CategoryBrief[];
  active?: string;
  q?: string;
}

export function CategoryTabs({ categories, active, q }: Props) {
  const strip = useRef<HTMLUListElement>(null);

  // On a phone the open tab can be outside the visible part of the strip.
  useEffect(() => {
    const list = strip.current;
    const tab = list?.querySelector<HTMLElement>("[aria-current]");
    if (list && tab) {
      list.scrollLeft = tab.offsetLeft - (list.clientWidth - tab.offsetWidth) / 2;
    }
  }, [active]);

  const tabs = [
    { slug: undefined, name: "All", color: null },
    ...categories.map(({ slug, name, color }) => ({ slug, name, color })),
  ];
  return (
    <nav aria-label="Categories" className="-mx-4 sm:mx-0">
      <ul
        ref={strip}
        className="flex gap-1.5 overflow-x-auto px-4 py-1 [scrollbar-width:none] sm:flex-wrap sm:px-0"
      >
        {tabs.map(({ slug, name, color }) => (
          <li key={slug ?? ""} className="shrink-0">
            <Link
              href={feedUrl({ category: slug, q })}
              aria-current={slug === active ? "page" : undefined}
              className="flex min-h-10 items-center gap-2 rounded-full border border-line px-4 text-caption font-medium text-muted transition-[background-color,border-color,color] duration-150 hover:border-line-strong hover:text-ink aria-[current=page]:border-ink aria-[current=page]:bg-ink aria-[current=page]:text-surface"
            >
              {slug && <CategoryDot color={color} />}
              {name}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
