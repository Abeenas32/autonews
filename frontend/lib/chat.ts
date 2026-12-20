import type { ChatSource } from "@/lib/types";

export type ChatEvent =
  | { type: "sources"; sources: ChatSource[] }
  | { type: "text"; text: string }
  | { type: "error"; message: string }
  | { type: "done" };

function parseEvent(block: string): ChatEvent | null {
  let name = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) name = line.slice(7);
    if (line.startsWith("data: ")) data = line.slice(6);
  }
  if (!name || !data) return null;
  const value: unknown = JSON.parse(data);
  if (name === "sources") return { type: "sources", sources: value as ChatSource[] };
  if (name === "text") return { type: "text", text: String(value) };
  if (name === "error") return { type: "error", message: String(value) };
  return name === "done" ? { type: "done" } : null;
}

/** Network parts can end anywhere, even inside a character, so events are put together first. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = parseEvent(block);
      if (event) yield event;
    }
    if (done) return;
  }
}

export type AnswerPart = { text: string } | { cite: number };

/** Splits "Fact [1]." into text and citations. Numbers without a source stay text. */
export function splitCitations(text: string, sourceCount: number): AnswerPart[] {
  const parts: AnswerPart[] = [];
  let end = 0;
  for (const match of text.matchAll(/\[(\d+)\]/g)) {
    const cite = Number(match[1]);
    if (cite < 1 || cite > sourceCount) continue;
    if (match.index > end) parts.push({ text: text.slice(end, match.index) });
    parts.push({ cite });
    end = match.index + match[0].length;
  }
  if (end < text.length) parts.push({ text: text.slice(end) });
  return parts;
}

export function citedNumbers(text: string, sourceCount: number): number[] {
  const numbers = splitCitations(text, sourceCount).flatMap((part) =>
    "cite" in part ? [part.cite] : [],
  );
  return [...new Set(numbers)].sort((a, b) => a - b);
}
