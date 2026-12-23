import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { StoryCard } from "@/components/story";
import { Timeline, dayNumber } from "@/components/timeline";
import type { Timeline as TimelineData } from "@/lib/types";
import { story } from "@/tests/fixtures";

vi.mock("@/app/actions", () => ({ rateStory: vi.fn() }));
afterEach(cleanup);

const TIMELINE: TimelineData = {
  id: 1,
  title: "Leadership crisis",
  entries: [
    {
      story_id: 4,
      date: "2026-12-01T09:00:00Z",
      headline: "Board fires CEO",
      text: "The board removed the CEO.",
      coverage_count: 3,
    },
    {
      story_id: 7,
      date: "2026-12-03T18:00:00Z",
      headline: "CEO returns",
      text: "The CEO is back.",
      coverage_count: 1,
    },
  ],
};

it("counts days from the first chapter", () => {
  expect(dayNumber("2026-12-01T09:00:00Z", "2026-12-01T20:00:00Z")).toBe(1);
  expect(dayNumber("2026-12-01T09:00:00Z", "2026-12-03T18:00:00Z")).toBe(3);
});

it("shows chapters in order and marks the open story without linking it", () => {
  render(<Timeline timeline={TIMELINE} current={7} timeZone="UTC" />);
  expect(screen.getByRole("heading", { name: "Leadership crisis" })).toBeTruthy();
  const [first, second] = within(screen.getByRole("list")).getAllByRole("listitem");
  expect(first?.textContent).toContain("Day 1");
  expect(first?.textContent).toContain("3 sources");
  expect(within(first!).getByRole("link", { name: "Board fires CEO" }).getAttribute("href")).toBe(
    "/story/4",
  );
  expect(second?.getAttribute("aria-current")).toBe("step");
  expect(second?.textContent).toContain("Day 3");
  expect(within(second!).queryByRole("link")).toBeNull();
});

it("links to the timeline only when the story has one", () => {
  const { rerender } = render(<StoryCard story={story()} now={new Date()} />);
  expect(screen.queryByRole("link", { name: "Timeline" })).toBeNull();
  rerender(<StoryCard story={story({ thread_id: 2 })} now={new Date()} />);
  expect(screen.getByRole("link", { name: "Timeline" }).getAttribute("href")).toBe("/story/1");
});
