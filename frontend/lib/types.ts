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

export interface Article {
  id: number;
  url: string;
  headline: string;
  intro: string;
  tags: string[];
  published_at: string;
  source: { id: number; name: string };
  categories: CategoryBrief[];
}

export interface ArticlePage {
  items: Article[];
  total: number;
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
