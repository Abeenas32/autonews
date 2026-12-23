import type { Metadata } from "next";

import { Chat } from "@/components/chat";
import { ApiDownNotice } from "@/components/notice";
import { Page } from "@/components/page";
import { ApiError, getCategories } from "@/lib/api";

export const metadata: Metadata = { title: "Chat" };
export const dynamic = "force-dynamic";

async function load() {
  try {
    return await getCategories();
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
}

export default async function ChatPage() {
  const categories = await load();
  return (
    <Page current="/chat">
      {categories instanceof ApiError ? (
        <ApiDownNotice message={categories.message} />
      ) : (
        <Chat categories={categories.filter(({ enabled }) => enabled)} />
      )}
    </Page>
  );
}
