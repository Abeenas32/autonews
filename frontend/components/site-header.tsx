import Link from "next/link";
import type { ReactNode } from "react";

import { signOut } from "@/app/login/actions";
import { hasLogin } from "@/lib/auth";

const PAGES = [
  { href: "/chat", name: "Chat" },
  { href: "/watchlist", name: "Watchlist" },
  { href: "/categories", name: "Edit categories" },
];

interface Props {
  /** Path of the open page. */
  current?: string;
  children?: ReactNode;
}

export function SiteHeader({ current, children }: Props) {
  return (
    <header className="flex flex-wrap items-center gap-x-6 gap-y-3 pt-5 pb-4">
      <Link href="/" className="text-2xl font-bold">
        News Agent
      </Link>
      {children}
      <nav aria-label="Main" className="flex flex-wrap items-center gap-x-5 gap-y-1 sm:ml-auto">
        {PAGES.map(({ href, name }) => (
          <Link
            key={href}
            href={href}
            aria-current={href === current ? "page" : undefined}
            className="font-medium underline-offset-4 hover:underline aria-[current=page]:underline aria-[current=page]:decoration-2"
          >
            {name}
          </Link>
        ))}
        {hasLogin() && (
          <form action={signOut}>
            <button className="font-medium underline-offset-4 hover:underline">Sign out</button>
          </form>
        )}
      </nav>
    </header>
  );
}
