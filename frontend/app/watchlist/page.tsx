import type { Metadata } from "next";

import { ApiDownNotice } from "@/components/notice";
import { Page } from "@/components/page";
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
    <Page current="/watchlist">
      {entries instanceof ApiError ? (
        <ApiDownNotice message={entries.message} />
      ) : (
        <WatchlistManager entries={entries} />
      )}
    </Page>
  );
}
