import type { Article } from "@/lib/types";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

export function timeAgo(iso: string, now: Date): string {
  const age = now.getTime() - new Date(iso).getTime();
  if (age < MINUTE) return "just now";
  if (age < HOUR) return `${Math.floor(age / MINUTE)} min ago`;
  if (age < DAY) return `${Math.floor(age / HOUR)} h ago`;
  const days = Math.floor(age / DAY);
  return days === 1 ? "1 day ago" : `${days} days ago`;
}

function dayKey(date: Date, timeZone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short" }).format(date);
}

export function dayLabel(date: Date, now: Date, timeZone: string): string {
  const key = dayKey(date, timeZone);
  if (key === dayKey(now, timeZone)) return "Today";
  if (key === dayKey(new Date(now.getTime() - DAY), timeZone)) return "Yesterday";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(date);
}

export interface DayGroup {
  label: string;
  articles: Article[];
}

/** Groups articles, already sorted by date, under one label per day. */
export function groupByDay(articles: Article[], now: Date, timeZone: string): DayGroup[] {
  const groups: DayGroup[] = [];
  for (const article of articles) {
    const label = dayLabel(new Date(article.published_at), now, timeZone);
    const last = groups.at(-1);
    if (last?.label === label) last.articles.push(article);
    else groups.push({ label, articles: [article] });
  }
  return groups;
}

/** "a, b,, a" becomes ["a", "b"]. */
export function parseKeywords(text: string): string[] {
  return [...new Set(text.split(/[,\n]/).map((word) => word.trim()).filter(Boolean))];
}
