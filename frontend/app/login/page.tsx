import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { LoginForm } from "@/components/login-form";
import { isSignedIn } from "@/lib/auth";

export const metadata: Metadata = { title: "Sign in" };
export const dynamic = "force-dynamic";

export default async function LoginPage() {
  if (await isSignedIn()) redirect("/");
  return (
    <main className="mx-auto mt-16 max-w-sm rounded-lg bg-sheet px-5 py-6 sm:px-8">
      <h1 className="text-2xl font-bold">News Agent</h1>
      <LoginForm />
    </main>
  );
}
