/** Login settings, shared by the proxy and the pages. Server only. */

export interface AuthConfig {
  url: string;
  key: string;
  email: string;
}

type Env = Record<string, string | undefined>;

/**
 * "off" only during development. A production build without settings is "broken" and
 * must refuse every request instead of showing the news to anyone.
 */
export function readAuthConfig(env: Env): AuthConfig | "off" | "broken" {
  const { SUPABASE_URL: url, SUPABASE_PUBLISHABLE_KEY: key, ALLOWED_EMAIL: email } = env;
  if (url && key && email) return { url, key, email };
  if (url || key || email || env.NODE_ENV === "production") return "broken";
  return "off";
}

export function isAllowed(email: unknown, config: AuthConfig): boolean {
  return (
    typeof email === "string" && email.trim().toLowerCase() === config.email.trim().toLowerCase()
  );
}

export const BROKEN_MESSAGE =
  "Login is not set up. Set SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and ALLOWED_EMAIL.";
