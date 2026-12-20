"use client";

import { useActionState } from "react";

import { signIn } from "@/app/login/actions";

export function LoginForm() {
  const [state, action, pending] = useActionState(signIn, {});
  return (
    <form action={action} className="mt-4 space-y-4">
      <div>
        <label htmlFor="email" className="font-medium">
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
        <label htmlFor="password" className="font-medium">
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
      {state.error && (
        <p role="alert" className="font-medium text-danger">
          {state.error}
        </p>
      )}
      <button disabled={pending} className="button button-primary">
        {pending ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
