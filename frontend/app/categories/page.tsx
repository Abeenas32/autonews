import type { Metadata } from "next";
import Link from "next/link";

import { CategoryManager } from "@/components/category-manager";
import { ApiDownNotice } from "@/components/notice";
import { ResortNotice } from "@/components/resort-notice";
import { SiteHeader } from "@/components/site-header";
import { ApiError, getCategories, getResortStatus } from "@/lib/api";

export const metadata: Metadata = { title: "Edit categories" };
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
    <>
      <SiteHeader>
        <Link href="/" className="ml-auto font-medium underline underline-offset-4">
          Back to the news
        </Link>
      </SiteHeader>
      {data instanceof ApiError ? (
        <main className="rounded-lg bg-sheet px-4 sm:px-8">
          <ApiDownNotice message={data.message} />
        </main>
      ) : (
        <>
          <ResortNotice status={data.status} />
          <main className="rounded-lg bg-sheet px-4 py-6 sm:px-8">
            <CategoryManager categories={data.categories} status={data.status} />
          </main>
        </>
      )}
    </>
  );
}
