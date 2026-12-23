"use client";

import { useActionState } from "react";

import { signIn } from "@/app/login/actions";
import { ErrorText } from "@/components/notice";

export function LoginForm() {
  const [state, action, pending] = useActionState(signIn, {});
  return (
    <form action={action} className="mt-8 space-y-5">
      <div>
        <label htmlFor="email" className="text-caption font-medium">
          Email
        </label>
        <input
          id="email"
          name="email"
          type="email"
          required
          autoComplete="username"
          defaultValue={state.email}
          className="field mt-1"
        />
      </div>
      <div>
        <label htmlFor="password" className="text-caption font-medium">
          Password
        </label>
        <input
          id="password"
          name="password"
          type="password"
          required
          autoComplete="current-password"
          className="field mt-1"
        />
      </div>
      <ErrorText>{state.error}</ErrorText>
      <button disabled={pending} className="button button-primary w-full">
        {pending ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
