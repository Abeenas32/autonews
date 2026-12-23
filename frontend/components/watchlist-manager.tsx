"use client";

import { Plus, X } from "lucide-react";
import { type CSSProperties, type FormEvent, useState, useTransition } from "react";

import { addWatchEntry, removeWatchEntry } from "@/app/actions";
import { ErrorText } from "@/components/notice";
import { PageTitle } from "@/components/page-title";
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
      <PageTitle eyebrow="Alerts" title="Watchlist">
        You get a Telegram message when there is important news about one of these. A name must
        appear in the story exactly as you write it. Topics also match stories with a similar
        meaning.
      </PageTitle>
      <form onSubmit={add} className="mt-10 flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <label htmlFor="term" className="text-caption font-medium">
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
          <label htmlFor="kind" className="text-caption font-medium">
            Type
          </label>
          <select id="kind" name="kind" className="field mt-1">
            {KINDS.map(({ value, label }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <button disabled={pending} className="button button-primary">
          <Plus aria-hidden className="size-4" strokeWidth={2} />
          Watch
        </button>
      </form>
      <div className="mt-3">
        <ErrorText>{error}</ErrorText>
      </div>
      {entries.length === 0 ? (
        <p className="mt-10 text-muted">You are not watching anything yet.</p>
      ) : (
        <ul className="mt-10 divide-y divide-line border-y border-line">
          {entries.map(({ id, term, kind }, index) => (
            <li
              key={id}
              className="stagger flex items-center gap-4 py-3.5"
              style={{ "--i": index } as CSSProperties}
            >
              <span className="min-w-0 flex-1 text-headline font-semibold break-words">{term}</span>
              <span className="eyebrow">{KINDS.find(({ value }) => value === kind)?.label}</span>
              <button
                aria-label={`Stop watching ${term}`}
                title="Remove"
                disabled={pending}
                onClick={() => run(() => removeWatchEntry(id))}
                className="icon-button"
              >
                <X aria-hidden className="size-[1.125rem]" strokeWidth={1.75} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
