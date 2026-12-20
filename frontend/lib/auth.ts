import "server-only";

import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { type AuthConfig, BROKEN_MESSAGE, isAllowed, readAuthConfig } from "@/lib/auth-config";

export async function supabase(config: AuthConfig) {
  const store = await cookies();
  return createServerClient(config.url, config.key, {
    cookies: {
      getAll: () => store.getAll(),
      setAll(changes) {
        try {
          for (const { name, value, options } of changes) store.set(name, value, options);
        } catch {
          // Pages cannot set cookies. The proxy has already refreshed the session.
        }
      },
    },
  });
}

/** Whether the current request may see the news. Checked once per request. */
export const isSignedIn = cache(async (): Promise<boolean> => {
  const config = readAuthConfig(process.env);
  if (config === "off") return true;
  if (config === "broken") throw new Error(BROKEN_MESSAGE);
  const { data } = await (await supabase(config)).auth.getClaims();
  return isAllowed(data?.claims.email, config);
});

/** Called before every API request, so a page that skips the proxy still shows nothing. */
export async function requireUser(): Promise<void> {
  if (!(await isSignedIn())) redirect("/login");
}

export const hasLogin = (): boolean => readAuthConfig(process.env) !== "off";
