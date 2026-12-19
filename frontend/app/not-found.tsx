import Link from "next/link";

import { Notice } from "@/components/notice";
import { SiteHeader } from "@/components/site-header";

export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main className="rounded-lg bg-sheet px-4 sm:px-8">
        <Notice title="This page doesn’t exist">
          <p>The category may have been deleted.</p>
          <Link href="/" className="underline underline-offset-4">
            See all stories
          </Link>
        </Notice>
      </main>
    </>
  );
}
