/**
 * Backend client. Server only: browsers never talk to the API directly, so it
 * needs no CORS and a future API token stays secret.
 */
import "server-only";

import { errorMessage } from "@/lib/errors";
import type { ArticlePage, Category, CategoryInput, ResortStatus } from "@/lib/types";

const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 15_000;

export class ApiError extends Error {
  /** status 0 means the API could not be reached. */
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request(path: string, method = "GET", body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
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

export interface ArticleQuery {
  category?: string;
  q?: string;
  limit: number;
  offset: number;
}

export function getArticles({ category, q, limit, offset }: ArticleQuery): Promise<ArticlePage> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (category) params.set("category", category);
  if (q) params.set("q", q);
  return getJson(`/articles?${params}`);
}

export const getCategories = (): Promise<Category[]> => getJson("/categories");
export const getResortStatus = (): Promise<ResortStatus> => getJson("/categories/resort");

export const createCategory = (input: CategoryInput) => request("/categories", "POST", input);
export const updateCategory = (id: number, input: CategoryInput) =>
  request(`/categories/${id}`, "PATCH", input);
export const deleteCategory = (id: number) => request(`/categories/${id}`, "DELETE");
export const reorderCategories = (ids: number[]) => request("/categories/order", "PUT", { ids });
export const startResort = () => request("/categories/resort", "POST");
