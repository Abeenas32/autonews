/** API shapes. Keep in step with backend/app/schemas/. */

export interface CategoryBrief {
  id: number;
  name: string;
  slug: string;
  icon: string | null;
  color: string | null;
}

export interface Category extends CategoryBrief {
  description: string;
  keywords: string[];
  sort_order: number;
  enabled: boolean;
  is_fallback: boolean;
}

export type Rating = 1 | -1;

export interface StoryArticle {
  id: number;
  url: string;
  headline: string;
  source: string;
  published_at: string;
}

/** One event, with every article about it. */
export interface Story {
  id: number;
  headline: string;
  intro: string;
  url: string;
  first_seen: string;
  last_updated: string;
  coverage_count: number;
  rating: Rating | null;
  categories: CategoryBrief[];
  articles: StoryArticle[];
}

export interface StoryPage {
  items: Story[];
  total: number;
}

export type WatchKind = "person" | "team" | "company" | "topic";

export interface WatchEntry {
  id: number;
  term: string;
  kind: WatchKind;
  created_at: string;
}

export interface ResortStatus {
  running: boolean;
  last_updated: number | null;
  last_failed: number | null;
}

export interface CategoryInput {
  name: string;
  description: string;
  keywords: string[];
  color: string;
  enabled?: boolean;
}

export type ActionResult = { ok: true } | { ok: false; error: string };

/** An article behind an answer. Its position in the list is its citation number. */
export interface ChatSource {
  title: string;
  url: string;
  source: string;
  published_at: string;
}
