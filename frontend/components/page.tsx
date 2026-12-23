import type { ReactNode } from "react";

import { SiteHeader } from "@/components/site-header";

interface Props {
  /** Path of the open page, for the navigation. */
  current?: string;
  /** "read" for text pages, "page" for the feed. */
  width?: "read" | "page";
  children: ReactNode;
}

/** Header plus the main column. Every page renders inside this. */
export function Page({ current, width = "read", children }: Props) {
  return (
    <>
      <SiteHeader current={current} />
      <main
        id="content"
        className={`mx-auto px-4 pt-8 pb-24 sm:px-6 sm:pt-12 ${
          width === "page" ? "max-w-page" : "max-w-read"
        }`}
      >
        {children}
      </main>
    </>
  );
}
