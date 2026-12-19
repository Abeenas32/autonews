import type { ReactNode } from "react";

/** A full-sheet message for empty and error states. */
export function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="max-w-[60ch] py-10">
      <h2 className="text-2xl font-semibold">{title}</h2>
      <div className="mt-2 space-y-3">{children}</div>
    </div>
  );
}

export function Command({ children }: { children: string }) {
  return (
    <pre className="overflow-x-auto rounded-md bg-drawer px-4 py-3 text-sm">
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
