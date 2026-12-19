"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { ALL_COLOR, tabStyle } from "@/lib/color";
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
    { slug: undefined, name: "All", color: ALL_COLOR },
    ...categories.map(({ slug, name, color }) => ({ slug, name, color })),
  ];
  return (
    <nav aria-label="Categories">
      <ul ref={strip} className="relative flex gap-1 overflow-x-auto px-2 pt-1 sm:px-4">
        {tabs.map(({ slug, name, color }) => (
          <li key={slug ?? ""} className="shrink-0">
            <Link
              href={feedUrl({ category: slug, q })}
              aria-current={slug === active ? "page" : undefined}
              style={tabStyle(color)}
              className="folder-tab block px-3.5 pt-3 pb-1.5 text-lg leading-tight font-medium focus-visible:-outline-offset-4"
            >
              {name}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
