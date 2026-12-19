import Link from "next/link";
import type { ReactNode } from "react";

export function SiteHeader({ children }: { children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center gap-x-6 gap-y-3 pt-5 pb-4">
      <Link href="/" className="text-2xl font-bold">
        News Agent
      </Link>
      {children}
    </header>
  );
}
