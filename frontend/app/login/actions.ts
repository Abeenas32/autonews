"use server";

import { redirect } from "next/navigation";

import { supabase } from "@/lib/auth";
import { isAllowed, readAuthConfig } from "@/lib/auth-config";

export interface LoginState {
  error?: string;
  email?: string;
}

export async function signIn(_: LoginState, form: FormData): Promise<LoginState> {
  const config = readAuthConfig(process.env);
  if (typeof config === "string") redirect("/");
  const email = String(form.get("email") ?? "").trim();
  const password = String(form.get("password") ?? "");
  // One message for every failure, so it does not reveal which address has access.
  const failed = { email, error: "Wrong email or password." };
  if (!isAllowed(email, config)) return failed;
  const { error } = await (await supabase(config)).auth.signInWithPassword({ email, password });
  if (error) {
    const unreachable = error.status === undefined || error.status >= 500 || error.status === 429;
    return unreachable ? { email, error: "Can’t sign in right now. Try again shortly." } : failed;
  }
  redirect("/");
}

export async function signOut(): Promise<void> {
  const config = readAuthConfig(process.env);
  if (typeof config !== "string") await (await supabase(config)).auth.signOut();
  redirect("/login");
}
