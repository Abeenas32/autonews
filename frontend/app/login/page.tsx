import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { LoginForm } from "@/components/login-form";
import { isSignedIn } from "@/lib/auth";

export const metadata: Metadata = { title: "Sign in" };
export const dynamic = "force-dynamic";

export default async function LoginPage() {
  if (await isSignedIn()) redirect("/");
  return (
    <main id="content" className="grid min-h-dvh place-items-center px-4 py-12">
      <div className="animate-rise w-full max-w-sm">
        <p className="eyebrow">Personal edition</p>
        <h1 className="mt-2 text-title font-semibold">News Agent</h1>
        <p className="mt-2 text-muted">Sign in to read your news.</p>
        <LoginForm />
      </div>
    </main>
  );
}
