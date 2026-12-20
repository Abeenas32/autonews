"use server";

import { revalidatePath } from "next/cache";

import * as api from "@/lib/api";
import type { ActionResult, CategoryInput, Rating, WatchKind } from "@/lib/types";

async function run(change: () => Promise<unknown>): Promise<ActionResult> {
  try {
    await change();
  } catch (error) {
    if (error instanceof api.ApiError) return { ok: false, error: error.message };
    throw error;
  }
  revalidatePath("/", "layout");
  return { ok: true };
}

export async function saveCategory(
  id: number | null,
  input: CategoryInput,
): Promise<ActionResult> {
  return run(() => (id === null ? api.createCategory(input) : api.updateCategory(id, input)));
}

export async function removeCategory(id: number): Promise<ActionResult> {
  return run(() => api.deleteCategory(id));
}

export async function reorderCategories(ids: number[]): Promise<ActionResult> {
  return run(() => api.reorderCategories(ids));
}

export async function resortStories(): Promise<ActionResult> {
  return run(() => api.startResort());
}

export async function rateStory(id: number, rating: Rating | null): Promise<ActionResult> {
  return run(() => api.rateStory(id, rating));
}

export async function addWatchEntry(term: string, kind: WatchKind): Promise<ActionResult> {
  return run(() => api.addWatchEntry(term, kind));
}

export async function removeWatchEntry(id: number): Promise<ActionResult> {
  return run(() => api.deleteWatchEntry(id));
}
