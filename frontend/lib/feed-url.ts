export interface FeedParams {
  category?: string;
  q?: string;
  page?: number;
}

export function feedUrl({ category, q, page }: FeedParams): string {
  const params = new URLSearchParams();
  if (category) params.set("category", category);
  if (q) params.set("q", q);
  if (page && page > 1) params.set("page", String(page));
  const query = params.toString();
  return query ? `/?${query}` : "/";
}

type RawParam = string | string[] | undefined;

function first(value: RawParam): string | undefined {
  return (Array.isArray(value) ? value[0] : value)?.trim() || undefined;
}

/** Reads the address bar, where anything can be typed. */
export function parseFeedParams(
  raw: Record<string, RawParam>,
): FeedParams & { page: number } {
  const page = Number(first(raw.page) ?? 1);
  return {
    category: first(raw.category),
    q: first(raw.q)?.slice(0, 200),
    page: Number.isInteger(page) && page >= 1 && page <= 1000 ? page : 1,
  };
}
