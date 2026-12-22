import Link from "next/link";

import { signOut } from "@/app/login/actions";
import { hasLogin } from "@/lib/auth";

const PAGES = [
  { href: "/", name: "Feed" },
  { href: "/chat", name: "Chat" },
  { href: "/watchlist", name: "Watchlist" },
  { href: "/categories", name: "Categories" },
];

/** `current` is the path of the open page. */
export function SiteHeader({ current }: { current?: string }) {
  return (
    <header className="sticky top-0 z-(--z-header) border-b border-line bg-canvas">
      <div className="mx-auto flex h-14 max-w-page items-center gap-4 px-4 sm:px-6">
        <Link href="/" className="shrink-0 text-[1.0625rem] font-semibold tracking-[-0.02em]">
          News Agent
        </Link>
        <nav aria-label="Main" className="-mr-2 ml-auto min-w-0 overflow-x-auto">
          <ul className="flex items-center">
            {PAGES.map(({ href, name }) => (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={href === current ? "page" : undefined}
                  className="flex min-h-11 items-center rounded-full px-2.5 text-caption sm:px-3 font-medium text-muted transition-colors duration-150 hover:text-ink aria-[current=page]:text-ink"
                >
                  {name}
                </Link>
              </li>
            ))}
            {hasLogin() && (
              <li>
                <form action={signOut}>
                  <button className="min-h-11 rounded-full px-2.5 text-caption sm:px-3 font-medium text-muted transition-colors duration-150 hover:text-ink">
                    Sign out
                  </button>
                </form>
              </li>
            )}
          </ul>
        </nav>
      </div>
    </header>
  );
}
