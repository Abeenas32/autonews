"use client";

import { type FormEvent, useState, useTransition } from "react";

import { addWatchEntry, removeWatchEntry } from "@/app/actions";
import type { ActionResult, WatchEntry, WatchKind } from "@/lib/types";

const KINDS: { value: WatchKind; label: string }[] = [
  { value: "person", label: "Person" },
  { value: "team", label: "Team" },
  { value: "company", label: "Company" },
  { value: "topic", label: "Topic" },
];

export function WatchlistManager({ entries }: { entries: WatchEntry[] }) {
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();

  function run(action: () => Promise<ActionResult>, onDone?: () => void) {
    startTransition(async () => {
      const result = await action();
      setError(result.ok ? undefined : result.error);
      if (result.ok) onDone?.();
    });
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const term = String(data.get("term") ?? "");
    const kind = KINDS.find(({ value }) => value === data.get("kind"))?.value ?? "topic";
    run(
      () => addWatchEntry(term, kind),
      () => form.reset(),
    );
  }

  return (
    <>
      <h1 className="text-3xl font-semibold">Your watchlist</h1>
      <p className="mt-2 max-w-[65ch]">
        You get a Telegram message when there is important news about one of these. A name must
        appear in the story exactly as you write it. Topics also match stories with a similar
        meaning.
      </p>
      <form onSubmit={add} className="mt-5 flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <label htmlFor="term" className="font-medium">
            What to watch
          </label>
          <input
            id="term"
            name="term"
            required
            minLength={2}
            maxLength={80}
            placeholder="Arsenal"
            className="field mt-1"
          />
        </div>
        <div>
          <label htmlFor="kind" className="font-medium">
            Type
          </label>
          <select id="kind" name="kind" className="field mt-1 h-11">
            {KINDS.map(({ value, label }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <button disabled={pending} className="button button-primary h-11">
          Watch
        </button>
      </form>
      {error && (
        <p role="alert" className="mt-3 font-medium text-danger">
          {error}
        </p>
      )}
      {entries.length === 0 ? (
        <p className="mt-6 text-muted">You are not watching anything yet.</p>
      ) : (
        <ul className="mt-6 divide-y divide-line border-y border-line">
          {entries.map(({ id, term, kind }) => (
            <li key={id} className="flex items-center gap-4 py-3">
              <span className="min-w-0 flex-1 text-lg font-semibold break-words">{term}</span>
              <span className="text-muted">
                {KINDS.find(({ value }) => value === kind)?.label}
              </span>
              <button
                aria-label={`Stop watching ${term}`}
                disabled={pending}
                onClick={() => run(() => removeWatchEntry(id))}
                className="button"
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
