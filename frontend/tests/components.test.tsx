import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { removeCategory, reorderCategories, saveCategory } from "@/app/actions";
import { CategoryManager } from "@/components/category-manager";
import { CategoryTabs } from "@/components/category-tabs";
import { Story } from "@/components/story";
import { article, category } from "@/tests/fixtures";

vi.mock("@/app/actions", () => ({
  saveCategory: vi.fn(),
  removeCategory: vi.fn(),
  reorderCategories: vi.fn(),
  resortStories: vi.fn(),
}));

const TECH = category();
const SPORTS = category({ id: 2, name: "Sports", slug: "sports" });
const OTHER = category({ id: 3, name: "Other", slug: "other", is_fallback: true });
const IDLE = { running: false, last_updated: null, last_failed: null };

beforeEach(() => {
  for (const action of [saveCategory, removeCategory, reorderCategories]) {
    vi.mocked(action).mockReset().mockResolvedValue({ ok: true });
  }
});
afterEach(cleanup);

it("shows tabs in the given order and marks the open one", () => {
  render(<CategoryTabs categories={[SPORTS, TECH]} active="tech" q="cup" />);
  const links = screen.getAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual(["All", "Sports", "Tech"]);
  expect(links.map((link) => link.getAttribute("aria-current"))).toEqual([null, null, "page"]);
  expect(links[1]?.getAttribute("href")).toBe("/?category=sports&q=cup");
});

it("shows a story without repeating the open category", () => {
  render(
    <Story
      article={article({ categories: [TECH, SPORTS] })}
      now={new Date("2026-12-19T12:00:00Z")}
      activeCategory="tech"
    />,
  );
  const link = screen.getByRole("link", { name: "A headline" });
  expect(link.getAttribute("href")).toBe("https://example.com/story");
  expect(link.getAttribute("rel")).toContain("noopener");
  expect(screen.getByText("2 h ago")).toBeTruthy();
  expect(screen.queryByText("Tech")).toBeNull();
  expect(screen.getByText("Sports")).toBeTruthy();
});

const manager = () =>
  render(<CategoryManager categories={[TECH, SPORTS, OTHER]} status={IDLE} />);

it("adds a category", async () => {
  manager();
  fireEvent.click(screen.getByRole("button", { name: "Add category" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Cricket" } });
  fireEvent.change(screen.getByLabelText(/Keywords/), { target: { value: "IPL, T20" } });
  fireEvent.click(screen.getByRole("button", { name: "Add category" }));
  await waitFor(() => expect(screen.queryByLabelText("Name")).toBeNull());
  expect(saveCategory).toHaveBeenCalledWith(
    null,
    expect.objectContaining({ name: "Cricket", keywords: ["IPL", "T20"] }),
  );
});

it("keeps the typed text when saving fails", async () => {
  vi.mocked(saveCategory).mockResolvedValue({ ok: false, error: "Name is taken" });
  manager();
  fireEvent.click(screen.getByRole("button", { name: "Edit Tech" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Sports" } });
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Name is taken");
  expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe("Sports");
});

it("asks before deleting and protects the fallback", async () => {
  manager();
  expect(screen.queryByRole("button", { name: "Delete Other" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Delete Tech" }));
  expect(removeCategory).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Delete category" }));
  await waitFor(() => expect(removeCategory).toHaveBeenCalledWith(1));
});

it("moves a category", async () => {
  manager();
  const [first] = screen.getAllByRole("listitem");
  expect(
    within(first!).getByRole<HTMLButtonElement>("button", { name: "Move Tech up" }).disabled,
  ).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Move Tech down" }));
  await waitFor(() => expect(reorderCategories).toHaveBeenCalledWith([2, 1, 3]));
});
