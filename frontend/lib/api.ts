/**
 * Backend client. Server only: browsers never talk to the API directly, so it
 * needs no CORS and the API token stays secret. Every request checks the login.
 */
import "server-only";

import { requireUser } from "@/lib/auth";
import { errorMessage } from "@/lib/errors";
import type {
  Category,
  CategoryInput,
  Rating,
  ResortStatus,
  Source,
  Story,
  StoryPage,
  Timeline,
  WatchEntry,
  WatchKind,
} from "@/lib/types";

export const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
// A sleeping free-tier API needs about a minute to start.
const TIMEOUT_MS = 80_000;

export class ApiError extends Error {
  /** status 0 means the API could not be reached. */
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export function apiHeaders(hasBody: boolean): Record<string, string> {
  const token = process.env.API_TOKEN;
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(hasBody ? { "Content-Type": "application/json" } : {}),
  };
}

async function request(path: string, method = "GET", body?: unknown): Promise<Response> {
  await requireUser();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: apiHeaders(body !== undefined),
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "The news API is not responding. Start it, then try again.");
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null);
    throw new ApiError(response.status, errorMessage(data));
  }
  return response;
}

async function getJson<T>(path: string): Promise<T> {
  return (await (await request(path)).json()) as T;
}

export interface StoryQuery {
  category?: string;
  q?: string;
  /** Decides where a day starts; the API sorts by day first. */
  timeZone: string;
  limit: number;
  offset: number;
  /** Only stories updated within this many days. */
  days?: number;
}

export function getStories(query: StoryQuery): Promise<StoryPage> {
  const { category, q, timeZone, limit, offset, days } = query;
  const params = new URLSearchParams({
    tz: timeZone,
    limit: String(limit),
    offset: String(offset),
  });
  if (category) params.set("category", category);
  if (q) params.set("q", q);
  if (days) params.set("days", String(days));
  return getJson(`/stories?${params}`);
}

export const getTopStories = (): Promise<Story[]> => getJson("/stories/top");
export const getStory = (id: number): Promise<Story> => getJson(`/stories/${id}`);

/** null when the story is not part of a longer saga. */
export async function getTimeline(id: number): Promise<Timeline | null> {
  try {
    return await getJson<Timeline>(`/stories/${id}/timeline`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}
export const rateStory = (id: number, rating: Rating | null) =>
  rating === null
    ? request(`/stories/${id}/feedback`, "DELETE")
    : request(`/stories/${id}/feedback`, "PUT", { rating });

export const getCategories = (): Promise<Category[]> => getJson("/categories");
export const getSources = (): Promise<Source[]> => getJson("/sources");
export const getResortStatus = (): Promise<ResortStatus> => getJson("/categories/resort");

export const createCategory = (input: CategoryInput) => request("/categories", "POST", input);
export const updateCategory = (id: number, input: CategoryInput) =>
  request(`/categories/${id}`, "PATCH", input);
export const deleteCategory = (id: number) => request(`/categories/${id}`, "DELETE");
export const reorderCategories = (ids: number[]) => request("/categories/order", "PUT", { ids });
export const startResort = () => request("/categories/resort", "POST");

export const getWatchlist = (): Promise<WatchEntry[]> => getJson("/watchlist");
export const addWatchEntry = (term: string, kind: WatchKind) =>
  request("/watchlist", "POST", { term, kind });
export const deleteWatchEntry = (id: number) => request(`/watchlist/${id}`, "DELETE");
