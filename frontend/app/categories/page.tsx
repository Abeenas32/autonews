import type { Metadata } from "next";

import { CategoryManager } from "@/components/category-manager";
import { ApiDownNotice } from "@/components/notice";
import { Page } from "@/components/page";
import { ResortNotice } from "@/components/resort-notice";
import { ApiError, getCategories, getResortStatus } from "@/lib/api";

export const metadata: Metadata = { title: "Categories" };
export const dynamic = "force-dynamic"; // always show the current list

async function load() {
  try {
    const [categories, status] = await Promise.all([getCategories(), getResortStatus()]);
    return { categories, status };
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
}

export default async function CategoriesPage() {
  const data = await load();
  return (
    <Page current="/categories">
      {data instanceof ApiError ? (
        <ApiDownNotice message={data.message} />
      ) : (
        <>
          <ResortNotice status={data.status} />
          <CategoryManager categories={data.categories} status={data.status} />
        </>
      )}
    </Page>
  );
}
