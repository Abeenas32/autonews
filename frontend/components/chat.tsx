"use client";

import { ArrowUp, Square } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { PageTitle } from "@/components/page-title";
import { citedNumbers, readEvents, splitCitations } from "@/lib/chat";
import { errorMessage } from "@/lib/errors";
import type { CategoryBrief, ChatSource } from "@/lib/types";

const PERIODS = [
  { days: "", label: "Any time" },
  { days: "1", label: "Last 24 hours" },
  { days: "7", label: "Last 7 days" },
  { days: "30", label: "Last 30 days" },
];
const EXAMPLES = ["What happened in AI this week?", "What is new in Nepal today?"];
const HISTORY_TURNS = 6;
const HISTORY_CHARS = 4000;

interface Exchange {
  id: number;
  question: string;
  answer: string;
  sources: ChatSource[];
  error?: string;
}

export function Chat({ categories }: { categories: CategoryBrief[] }) {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => () => request.current?.abort(), []);

  async function ask(question: string, days: string, category: string) {
    const id = exchanges.length;
    const update = (change: (exchange: Exchange) => Partial<Exchange>) =>
      setExchanges((all) => all.map((one) => (one.id === id ? { ...one, ...change(one) } : one)));
    const history = exchanges
      .filter(({ answer, error }) => answer && !error)
      .flatMap(({ question, answer }) => [
        { role: "user", text: question },
        { role: "assistant", text: answer.slice(0, HISTORY_CHARS) },
      ])
      .slice(-HISTORY_TURNS);

    setExchanges((all) => [...all, { id, question, answer: "", sources: [] }]);
    setBusy(true);
    const controller = new AbortController();
    request.current = controller;
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          history,
          days: days ? Number(days) : null,
          category: category || null,
        }),
        signal: controller.signal,
      });
      if (!response.ok || !response.body) {
        const body: unknown = await response.json().catch(() => null);
        update(() => ({ error: errorMessage(body) }));
        return;
      }
      let finished = false;
      for await (const event of readEvents(response.body)) {
        if (event.type === "sources") update(() => ({ sources: event.sources }));
        if (event.type === "text") update(({ answer }) => ({ answer: answer + event.text }));
        if (event.type === "error") update(() => ({ error: event.message }));
        finished ||= event.type === "done" || event.type === "error";
      }
      if (!finished) update(() => ({ error: "The answer stopped early. Ask again." }));
    } catch {
      update(() => ({
        error: controller.signal.aborted ? "Stopped." : "The connection was lost. Ask again.",
      }));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const question = String(data.get("question") ?? "").trim();
    if (busy || question.length < 2) return;
    if (input.current) input.current.value = "";
    void ask(question, String(data.get("days") ?? ""), String(data.get("category") ?? ""));
  }

  return (
    <>
      <PageTitle eyebrow="Chat" title="Ask your news">
        Answers come only from the articles you have collected, with links to each source.
      </PageTitle>
      {exchanges.length === 0 && (
        <div className="animate-fade mt-8">
          <p className="eyebrow">Try</p>
          <ul className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <li key={example}>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void ask(example, "", "")}
                  className="button"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <ol className="mt-8 divide-y divide-line">
        {exchanges.map((exchange, index) => (
          <li key={exchange.id} className="animate-rise py-7">
            <h2 className="text-headline font-semibold">{exchange.question}</h2>
            <Answer exchange={exchange} pending={busy && index === exchanges.length - 1} />
          </li>
        ))}
      </ol>

      <form
        onSubmit={submit}
        className="sticky bottom-4 mt-4 rounded-lg border border-line-strong bg-surface p-2 shadow-[0_8px_30px_-12px_rgb(0_0_0/0.18)] focus-within:border-ink"
      >
        <input
          ref={input}
          name="question"
          required
          minLength={2}
          maxLength={500}
          autoComplete="off"
          aria-label="Your question"
          placeholder={exchanges.length ? "Ask a follow-up question" : "Ask about your news"}
          className="w-full min-w-0 bg-transparent px-3 pt-2 pb-3 placeholder:text-muted focus-visible:outline-none"
        />
        <div className="flex flex-wrap items-center gap-2">
          <select
            name="days"
            aria-label="Period"
            className="field min-h-10 w-auto rounded-full py-1.5 text-caption"
          >
            {PERIODS.map(({ days, label }) => (
              <option key={days} value={days}>
                {label}
              </option>
            ))}
          </select>
          <select
            name="category"
            aria-label="Category"
            className="field min-h-10 w-auto rounded-full py-1.5 text-caption"
          >
            <option value="">All categories</option>
            {categories.map(({ slug, name }) => (
              <option key={slug} value={slug}>
                {name}
              </option>
            ))}
          </select>
          {busy ? (
            <button
              type="button"
              onClick={() => request.current?.abort()}
              className="button ml-auto min-h-10"
            >
              <Square aria-hidden className="size-3.5 fill-current" />
              Stop
            </button>
          ) : (
            <button className="button button-primary ml-auto min-h-10">
              Ask
              <ArrowUp aria-hidden className="size-4" strokeWidth={2} />
            </button>
          )}
        </div>
      </form>
    </>
  );
}

function Answer({ exchange, pending }: { exchange: Exchange; pending: boolean }) {
  const { id, answer, sources, error } = exchange;
  const anchor = (number: number) => `answer-${id}-source-${number}`;
  const cited = citedNumbers(answer, sources.length);
  const status = sources.length ? "Reading the articles…" : "Searching your news…";
  return (
    <>
      <div aria-live="polite" aria-busy={pending} className="mt-2 max-w-[68ch]">
        {pending && !answer && <p className="animate-pulse-soft text-muted">{status}</p>}
        <p className="whitespace-pre-wrap">
          {splitCitations(answer, sources.length).map((part, index) =>
            "text" in part ? (
              part.text
            ) : (
              <a
                key={index}
                href={`#${anchor(part.cite)}`}
                aria-label={`Source ${part.cite}`}
                className="mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded-full bg-fill px-1.5 align-[0.1em] text-[0.6875rem] font-semibold transition-colors duration-150 hover:bg-ink hover:text-surface"
              >
                {part.cite}
              </a>
            ),
          )}
        </p>
        {error && (
          <p role="alert" className="mt-2 text-caption font-medium text-danger">
            {error}
          </p>
        )}
      </div>
      {!pending && cited.length > 0 && (
        <ul
          aria-label="Sources"
          className="animate-fade mt-5 space-y-2 border-t border-line pt-4 text-caption"
        >
          {cited.map((number) => {
            const source = sources[number - 1];
            if (!source) return null;
            return (
              <li
                key={number}
                id={anchor(number)}
                className="-mx-2 flex gap-2.5 rounded-md px-2 py-1 transition-colors duration-500 target:bg-fill"
              >
                <span className="w-4 shrink-0 text-right font-semibold text-muted">{number}</span>
                <span>
                  <a
                    href={source.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {source.title}
                  </a>{" "}
                  <span className="text-muted">
                    {source.source} · {source.published_at.slice(0, 10)}
                  </span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
