import { describe, expect, it } from "vitest";

import { isAllowed, readAuthConfig } from "@/lib/auth-config";

const FULL = {
  SUPABASE_URL: "https://x.supabase.co",
  SUPABASE_PUBLISHABLE_KEY: "key",
  ALLOWED_EMAIL: "me@example.com",
};

describe("readAuthConfig", () => {
  it("is off only in development without any setting", () => {
    expect(readAuthConfig({ NODE_ENV: "development" })).toBe("off");
    expect(readAuthConfig({ NODE_ENV: "production" })).toBe("broken");
  });

  it.each(Object.keys(FULL))("is broken without %s", (name) => {
    expect(readAuthConfig({ ...FULL, [name]: "", NODE_ENV: "development" })).toBe("broken");
  });

  it("reads complete settings", () => {
    expect(readAuthConfig(FULL)).toMatchObject({ email: "me@example.com" });
  });
});

it("allows only the owner", () => {
  const config = { url: "", key: "", email: "Me@Example.com" };
  expect(isAllowed("me@example.com", config)).toBe(true);
  for (const other of ["you@example.com", "", undefined, null, {}]) {
    expect(isAllowed(other, config)).toBe(false);
  }
});
