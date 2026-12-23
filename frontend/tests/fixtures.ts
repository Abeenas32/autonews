import type { Category, Story } from "@/lib/types";

export function category(values: Partial<Category> = {}): Category {
  return {
    id: 1,
    name: "Tech",
    slug: "tech",
    icon: null,
    color: "#3b82f6",
    description: "Gadgets",
    keywords: ["phones"],
    sort_order: 1,
    enabled: true,
    is_fallback: false,
    ...values,
  };
}

export function story(values: Partial<Story> = {}): Story {
  return {
    id: 1,
    headline: "A headline",
    intro: "An intro.",
    url: "https://example.com/story",
    first_seen: "2026-12-19T08:00:00Z",
    last_updated: "2026-12-19T10:00:00Z",
    coverage_count: 1,
    thread_id: null,
    rating: null,
    categories: [],
    articles: [
      {
        id: 1,
        url: "https://example.com/story",
        headline: "A headline",
        source: "Example",
        published_at: "2026-12-19T10:00:00Z",
      },
    ],
    ...values,
  };
}
