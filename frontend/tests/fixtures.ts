import type { Article, Category } from "@/lib/types";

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

export function article(values: Partial<Article> = {}): Article {
  return {
    id: 1,
    url: "https://example.com/story",
    headline: "A headline",
    intro: "An intro.",
    tags: [],
    published_at: "2026-12-19T10:00:00Z",
    source: { id: 1, name: "Example" },
    categories: [],
    ...values,
  };
}
