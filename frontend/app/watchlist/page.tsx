import type { Metadata } from "next";

import { ApiDownNotice } from "@/components/notice";
import { SiteHeader } from "@/components/site-header";
import { WatchlistManager } from "@/components/watchlist-manager";
import { ApiError, getWatchlist } from "@/lib/api";

export const metadata: Metadata = { title: "Watchlist" };
export const dynamic = "force-dynamic";

async function load() {
  try {
    return await getWatchlist();
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
}

export default async function WatchlistPage() {
  const entries = await load();
  return (
    <>
      <SiteHeader current="/watchlist" />
      <main className="rounded-lg bg-sheet px-4 py-6 sm:px-8">
        {entries instanceof ApiError ? (
          <ApiDownNotice message={entries.message} />
        ) : (
          <WatchlistManager entries={entries} />
        )}
      </main>
    </>
  );
}
