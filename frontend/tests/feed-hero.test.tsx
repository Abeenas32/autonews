import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { CategoryHero, FrontHero, pipelineStories, SearchHero } from "@/components/feed-hero";
import { LivePipeline, type PipelineStory } from "@/components/hero/live-pipeline";
import { category, story } from "@/tests/fixtures";
import { matchingMedia } from "@/tests/setup";

const REDUCED = "(prefers-reduced-motion: reduce)";
const NOW = new Date("2026-12-22T12:00:00Z");
const SEARCH = <input aria-label="Search all stories" />;

beforeEach(() => matchingMedia.clear());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function front(top = [story()]) {
  return render(
    <FrontHero
      date="Tuesday 22 December"
      now={NOW}
      top={top}
      search={SEARCH}
      stats={{ sources: 22, categories: 9, newToday: 34, lastUpdated: "2026-12-22T10:00:00Z" }}
    />,
  );
}

it("explains the app, its numbers and its steps", () => {
  matchingMedia.add(REDUCED); // numbers show their final value at once
  const { container } = front();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
    "Your news, already read.",
  );
  expect(screen.getByText(/reads 22 sources/)).toBeTruthy();

  const pairs = within(container.querySelector("dl")!)
    .getAllByRole("term")
    .map((term) => term.textContent);
  expect(pairs).toEqual(["new in 24 hours", "sources", "categories", "last update"]);
  expect(screen.getByText("2 h ago")).toBeTruthy();

  const steps = within(screen.getByRole("region", { name: "How it works" }))
    .getAllByRole("heading", { level: 3 })
    .map((step) => step.textContent);
  expect(steps).toEqual(["Collect", "Summarize", "Merge", "Rank for you"]);
  expect(screen.getByRole("link", { name: /Ask your news/ }).getAttribute("href")).toBe("/chat");
  expect(screen.getByRole("link", { name: /Get alerts/ }).getAttribute("href")).toBe("/watchlist");
});

it("leaves the preview out when there are no stories", () => {
  front([]);
  expect(screen.queryByRole("region", { name: /shown live/ })).toBeNull();
});

it("keeps at most three reports per story", () => {
  const articles = [1, 2, 3, 4].map((id) => ({ ...story().articles[0]!, id, source: `S${id}` }));
  const [preview] = pipelineStories([story({ articles, coverage_count: 4 })]);
  expect(preview!.reports.map(({ source }) => source)).toEqual(["S1", "S2", "S3"]);
  expect(preview!.coverage).toBe(4);
});

const STORIES: PipelineStory[] = [1, 2].map((id) => ({
  id,
  headline: `Headline ${id}`,
  intro: `Intro ${id}`,
  coverage: 2,
  category: { name: "World", color: null },
  reports: [
    { source: "Post", headline: `Post on ${id}` },
    { source: "Times", headline: `Times on ${id}` },
  ],
}));

const currentStep = () =>
  within(screen.getByRole("list", { name: "Pipeline steps" }))
    .getAllByRole("listitem")
    .find((step) => step.getAttribute("aria-current") === "step")?.textContent;

it("plays the pipeline, then moves to the next story", () => {
  vi.useFakeTimers();
  render(<LivePipeline stories={STORIES} />);
  expect(currentStep()).toBe("Collect");
  expect(screen.getByText("Post on 1")).toBeTruthy();

  for (let stage = 0; stage < 3; stage++) act(() => vi.advanceTimersByTime(1700));
  expect(currentStep()).toBe("Rank");
  expect(screen.getByText("#1 for you")).toBeTruthy();
  expect(screen.getByText("2 reports merged")).toBeTruthy();

  act(() => vi.advanceTimersByTime(4200));
  expect(currentStep()).toBe("Collect");
  expect(screen.getByText("Post on 2")).toBeTruthy();
});

it("stops when paused and lets the reader pick a story", () => {
  vi.useFakeTimers();
  render(<LivePipeline stories={STORIES} />);
  fireEvent.click(screen.getByRole("button", { name: "Pause the preview" }));
  act(() => vi.advanceTimersByTime(20_000));
  expect(currentStep()).toBe("Collect");

  fireEvent.click(screen.getByRole("button", { name: "Show story 2: Headline 2" }));
  expect(screen.getByText("Post on 2")).toBeTruthy();
  expect(screen.getByRole("link", { name: /Open story/ }).getAttribute("href")).toBe("/story/2");
});

it("shows the finished story at once under reduced motion", () => {
  matchingMedia.add(REDUCED);
  render(<LivePipeline stories={STORIES} />);
  expect(currentStep()).toBe("Rank");
  expect(screen.getByRole("heading", { level: 3 }).textContent).toBe("Headline 1");
});

it("describes a category", () => {
  render(<CategoryHero category={category()} total={1} search={SEARCH} />);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Tech");
  expect(screen.getByText("Gadgets")).toBeTruthy();
  expect(screen.getByText(/Category · 1 story$/)).toBeTruthy();
});

it("shows a search and the way back", () => {
  render(
    <SearchHero q="cup" total={3} scope="Sports" clearHref="/?category=sports" search={SEARCH} />,
  );
  expect(screen.getByText("Search in Sports")).toBeTruthy();
  expect(screen.getByText(/3 stories match/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Clear search" }).getAttribute("href")).toBe(
    "/?category=sports",
  );
});
