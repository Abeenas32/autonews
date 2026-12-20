"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";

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
      <h1 className="text-3xl font-semibold">Ask your news</h1>
      {exchanges.length === 0 && (
        <div className="mt-2 max-w-[65ch]">
          <p>Answers come only from the articles you have collected, with links to each source.</p>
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

      <ol className="mt-4 divide-y divide-line">
        {exchanges.map((exchange, index) => (
          <li key={exchange.id} className="py-5">
            <h2 className="text-xl font-semibold">{exchange.question}</h2>
            <Answer exchange={exchange} pending={busy && index === exchanges.length - 1} />
          </li>
        ))}
      </ol>

      <form onSubmit={submit} className="mt-2 flex flex-wrap gap-3 border-t border-line pt-5">
        <input
          ref={input}
          name="question"
          required
          minLength={2}
          maxLength={500}
          autoComplete="off"
          aria-label="Your question"
          placeholder={exchanges.length ? "Ask a follow-up question" : "Ask about your news"}
          className="field min-w-0 flex-1 basis-full"
        />
        <select name="days" aria-label="Period" className="field h-11 w-auto">
          {PERIODS.map(({ days, label }) => (
            <option key={days} value={days}>
              {label}
            </option>
          ))}
        </select>
        <select name="category" aria-label="Category" className="field h-11 w-auto">
          <option value="">All categories</option>
          {categories.map(({ slug, name }) => (
            <option key={slug} value={slug}>
              {name}
            </option>
          ))}
        </select>
        {busy ? (
          <button type="button" onClick={() => request.current?.abort()} className="button h-11">
            Stop
          </button>
        ) : (
          <button className="button button-primary h-11">Ask</button>
        )}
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
        {pending && !answer && <p className="text-muted">{status}</p>}
        <p className="whitespace-pre-wrap">
          {splitCitations(answer, sources.length).map((part, index) =>
            "text" in part ? (
              part.text
            ) : (
              <a
                key={index}
                href={`#${anchor(part.cite)}`}
                aria-label={`Source ${part.cite}`}
                className="mx-0.5 rounded bg-drawer px-1.5 text-sm font-medium hover:underline"
              >
                {part.cite}
              </a>
            ),
          )}
        </p>
        {error && (
          <p role="alert" className="mt-2 font-medium text-danger">
            {error}
          </p>
        )}
      </div>
      {!pending && cited.length > 0 && (
        <ul aria-label="Sources" className="mt-3 space-y-1.5 text-[0.9375rem]">
          {cited.map((number) => {
            const source = sources[number - 1];
            if (!source) return null;
            return (
              <li key={number} id={anchor(number)} className="flex gap-2 target:bg-drawer">
                <span className="w-5 shrink-0 text-right text-muted">{number}</span>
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
                    {source.source}, {source.published_at.slice(0, 10)}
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
