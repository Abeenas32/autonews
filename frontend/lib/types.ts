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

export interface Source {
  id: number;
  name: string;
  type: string;
  url: string;
  weight: number;
  default_category_id: number | null;
  enabled: boolean;
}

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
  /** Set when stories on other days continue this one; see getTimeline. */
  thread_id: number | null;
  rating: Rating | null;
  categories: CategoryBrief[];
  articles: StoryArticle[];
}

/** One chapter of a developing story. */
export interface TimelineEntry {
  story_id: number;
  date: string;
  headline: string;
  text: string;
  coverage_count: number;
}

export interface Timeline {
  id: number;
  title: string;
  entries: TimelineEntry[];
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
