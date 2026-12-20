import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { Chat } from "@/components/chat";
import { type ChatEvent, citedNumbers, readEvents, splitCitations } from "@/lib/chat";
import { category } from "@/tests/fixtures";

const SOURCE = {
  title: "Rocket launch",
  url: "https://example.com/rocket",
  source: "Example",
  published_at: "2026-12-19T10:00:00Z",
};

const event = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;

/** Cuts the bytes into tiny parts, like a slow network. */
function stream(text: string, size = 3): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size));
      controller.close();
    },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("reads events cut at any byte", async () => {
  const body = event("sources", [SOURCE]) + event("text", "नेपाल\n\n[1]") + event("done", null);
  const events: ChatEvent[] = [];
  for await (const one of readEvents(stream(body, 1))) events.push(one);
  expect(events).toEqual([
    { type: "sources", sources: [SOURCE] },
    { type: "text", text: "नेपाल\n\n[1]" },
    { type: "done" },
  ]);
});

it("splits citations", () => {
  expect(splitCitations("A [1][2]. B [9]", 2)).toEqual([
    { text: "A " },
    { cite: 1 },
    { cite: 2 },
    { text: ". B [9]" },
  ]);
  expect(citedNumbers("b [2] a [1] b [2]", 2)).toEqual([1, 2]);
});

function ask(question: string) {
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: question } });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));
}

it("shows the answer with its sources and sends the history", async () => {
  const answers = ["It flew [1].", "Yes."];
  const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(
      new Response(
        stream(event("sources", [SOURCE]) + event("text", answers.shift()) + event("done", null)),
      ),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<Chat categories={[category()]} />);
  fireEvent.change(screen.getByLabelText("Category"), { target: { value: "tech" } });
  ask("Did it fly?");
  const link = await screen.findByRole("link", { name: "Rocket launch" });
  expect(link.getAttribute("href")).toBe(SOURCE.url);
  expect(screen.getByRole("link", { name: "Source 1" })).toBeTruthy();

  ask("Sure?");
  await screen.findByText("Yes.");
  const body = JSON.parse(String(fetchMock.mock.calls[1]?.[1].body)) as unknown;
  expect(body).toEqual({
    question: "Sure?",
    history: [
      { role: "user", text: "Did it fly?" },
      { role: "assistant", text: "It flew [1]." },
    ],
    days: null,
    category: "tech",
  });
});

it.each([
  [new Response(stream(event("error", "AI is down"))), "AI is down"],
  [new Response(stream(event("text", "Half"))), "The answer stopped early. Ask again."],
  [Response.json({ detail: "Too many questions" }, { status: 429 }), "Too many questions"],
])("shows errors", async (response, message) => {
  vi.stubGlobal("fetch", () => Promise.resolve(response));
  render(<Chat categories={[]} />);
  ask("Hello?");
  expect((await screen.findByRole("alert")).textContent).toBe(message);
});
