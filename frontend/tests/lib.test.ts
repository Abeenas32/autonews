import { describe, expect, it } from "vitest";

import { contrast, textOn } from "@/lib/color";
import { errorMessage } from "@/lib/errors";
import { feedUrl, parseFeedParams } from "@/lib/feed-url";
import { dayLabel, groupByDay, parseKeywords, timeAgo } from "@/lib/format";
import { article } from "@/tests/fixtures";

const NOW = new Date("2026-12-19T12:00:00Z");
const KATHMANDU = "Asia/Kathmandu";

describe("timeAgo", () => {
  it.each([
    ["2026-12-19T11:59:40Z", "just now"],
    ["2026-12-19T11:15:00Z", "45 min ago"],
    ["2026-12-19T09:30:00Z", "2 h ago"],
    ["2026-12-18T10:00:00Z", "1 day ago"],
    ["2026-12-15T12:00:00Z", "4 days ago"],
    ["2026-12-19T12:05:00Z", "just now"],
  ])("%s is %s", (iso, expected) => {
    expect(timeAgo(iso, NOW)).toBe(expected);
  });
});

describe("days", () => {
  it("uses the reader's time zone, not UTC", () => {
    // 18:30 UTC is already 00:15 the next day in Nepal.
    const evening = new Date("2026-12-18T18:30:00Z");
    expect(dayLabel(evening, NOW, KATHMANDU)).toBe("Today");
    expect(dayLabel(evening, NOW, "UTC")).toBe("Yesterday");
    expect(dayLabel(new Date("2026-12-16T12:00:00Z"), NOW, KATHMANDU)).toContain("16 December");
  });

  it("groups stories in order", () => {
    const stories = ["2026-12-19T10:00:00Z", "2026-12-19T01:00:00Z", "2026-12-18T10:00:00Z"].map(
      (published_at, id) => article({ id, published_at }),
    );
    const groups = groupByDay(stories, NOW, KATHMANDU);
    expect(groups.map((g) => [g.label, g.articles.length])).toEqual([
      ["Today", 2],
      ["Yesterday", 1],
    ]);
  });
});

describe("feed URLs", () => {
  it("leaves out empty parts and encodes the rest", () => {
    expect(feedUrl({})).toBe("/");
    expect(feedUrl({ category: "ai", page: 1 })).toBe("/?category=ai");
    expect(feedUrl({ q: "a&b", page: 2 })).toBe("/?q=a%26b&page=2");
  });

  it("round-trips Nepali slugs", () => {
    const query = new URL(feedUrl({ category: "क्रिकेट" }), "http://x").searchParams;
    expect(parseFeedParams(Object.fromEntries(query)).category).toBe("क्रिकेट");
  });

  it.each(["0", "-1", "1.5", "abc", "99999999"])("treats page=%s as page 1", (page) => {
    expect(parseFeedParams({ page }).page).toBe(1);
  });

  it("takes the first of repeated parameters and drops blanks", () => {
    expect(parseFeedParams({ category: ["ai", "tech"], q: "  " })).toEqual({
      category: "ai",
      q: undefined,
      page: 1,
    });
  });
});

it("parses keywords", () => {
  expect(parseKeywords(" IPL, T20,, IPL\nWorld Cup ")).toEqual(["IPL", "T20", "World Cup"]);
});

it.each(["#ffffff", "#000000", "#f59e0b", "#3b82f6", "#22c55e", "#7f7f7f"])(
  "text on %s is readable",
  (color) => {
    expect(contrast(color, textOn(color))).toBeGreaterThanOrEqual(4);
  },
);

describe("errorMessage", () => {
  it("reads both FastAPI formats", () => {
    expect(errorMessage({ detail: "Already exists" })).toBe("Already exists");
    const detail = [{ loc: ["body", "name"], msg: "too short" }];
    expect(errorMessage({ detail })).toBe("name: too short");
  });

  it("has a fallback for anything else", () => {
    for (const body of [null, "oops", {}, { detail: [] }]) {
      expect(errorMessage(body)).toContain("went wrong");
    }
  });
});
