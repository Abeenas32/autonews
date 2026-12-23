import type { ReactNode } from "react";

/** Empty and error states: a calm message, never a dead end. */
export function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="animate-fade max-w-[56ch] py-16">
      <h2 className="text-headline font-semibold">{title}</h2>
      <div className="mt-2 space-y-4 text-muted">{children}</div>
    </div>
  );
}

export function Command({ children }: { children: string }) {
  return (
    <pre className="overflow-x-auto rounded-md border border-line bg-fill px-4 py-3 font-mono text-caption text-ink">
      <code>{children}</code>
    </pre>
  );
}

export function ApiDownNotice({ message }: { message: string }) {
  return (
    <Notice title="Can’t load your news">
      <p>{message}</p>
      <p>To start the API, run this in the backend folder:</p>
      <Command>uvicorn app.main:app --reload</Command>
    </Notice>
  );
}

/** Inline error after an action. */
export function ErrorText({ children }: { children?: string }) {
  if (!children) return null;
  return (
    <p role="alert" className="text-caption font-medium text-danger">
      {children}
    </p>
  );
}
