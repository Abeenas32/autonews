import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";

import { BROKEN_MESSAGE, isAllowed, readAuthConfig } from "@/lib/auth-config";

/** Refreshes the session cookie and sends visitors without a session to the login page. */
export async function proxy(request: NextRequest) {
  const config = readAuthConfig(process.env);
  if (config === "off") return NextResponse.next();
  if (config === "broken") return new NextResponse(BROKEN_MESSAGE, { status: 503 });

  let response = NextResponse.next({ request });
  const client = createServerClient(config.url, config.key, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(changes) {
        for (const { name, value } of changes) request.cookies.set(name, value);
        response = NextResponse.next({ request });
        for (const { name, value, options } of changes) response.cookies.set(name, value, options);
      },
    },
  });
  const { data } = await client.auth.getClaims();
  const signedIn = isAllowed(data?.claims.email, config);

  const { pathname } = request.nextUrl;
  if (signedIn || pathname === "/login") return response;
  if (pathname.startsWith("/api/")) return NextResponse.json({ detail: "Sign in first" }, { status: 401 });
  return NextResponse.redirect(new URL("/login", request.url));
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|icon.svg).*)"],
};
