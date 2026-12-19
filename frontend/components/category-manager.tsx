"use client";

import { useState, useTransition } from "react";

import { removeCategory, reorderCategories, resortStories } from "@/app/actions";
import { CategoryForm } from "@/components/category-form";
import { DEFAULT_COLOR } from "@/lib/color";
import type { ActionResult, Category, ResortStatus } from "@/lib/types";

type Open = { kind: "edit" | "delete"; id: number } | { kind: "add" } | null;

export function moved<T>(items: T[], from: number, to: number): T[] {
  const result = [...items];
  result.splice(to, 0, ...result.splice(from, 1));
  return result;
}

interface Props {
  categories: Category[];
  status: ResortStatus;
}

export function CategoryManager({ categories, status }: Props) {
  const [open, setOpen] = useState<Open>(null);
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();
  const fallback = categories.find(({ is_fallback }) => is_fallback)?.name ?? "Other";
  const close = () => setOpen(null);

  function run(action: () => Promise<ActionResult>) {
    startTransition(async () => {
      const result = await action();
      setError(result.ok ? undefined : result.error);
      if (result.ok) close();
    });
  }

  function move(from: number, to: number) {
    const ids = categories.map(({ id }) => id);
    run(() => reorderCategories(moved(ids, from, to)));
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-semibold">Your categories</h1>
        {open?.kind !== "add" && (
          <button onClick={() => setOpen({ kind: "add" })} className="button button-primary">
            Add category
          </button>
        )}
      </div>
      <p className="mt-2 max-w-[65ch]">
        These are your tabs, in this order. When you add or change one, stories from the last 7 days
        are sorted again.
      </p>
      {error && (
        <p role="alert" className="mt-3 font-medium text-danger">
          {error}
        </p>
      )}

      {open?.kind === "add" && <CategoryForm onDone={close} />}

      <ul className="mt-4 divide-y divide-line border-y border-line">
        {categories.map((category, index) => {
          const mode = open && "id" in open && open.id === category.id ? open.kind : null;
          return (
            <li key={category.id}>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                <span
                  aria-hidden
                  className="h-5 w-7 shrink-0 rounded-t-md"
                  style={{ background: category.color ?? DEFAULT_COLOR }}
                />
                <div className="min-w-0 flex-1 basis-52">
                  <h2 className="text-xl leading-tight font-semibold">
                    {category.name}
                    {!category.enabled && (
                      <span className="ml-2 text-base font-normal text-muted">Hidden</span>
                    )}
                  </h2>
                  <p className="text-[0.9375rem] text-muted">{category.description}</p>
                </div>
                <div className="flex gap-2">
                  <button
                    aria-label={`Move ${category.name} up`}
                    disabled={pending || index === 0}
                    onClick={() => move(index, index - 1)}
                    className="button"
                  >
                    ↑
                  </button>
                  <button
                    aria-label={`Move ${category.name} down`}
                    disabled={pending || index === categories.length - 1}
                    onClick={() => move(index, index + 1)}
                    className="button"
                  >
                    ↓
                  </button>
                  <button
                    aria-label={`Edit ${category.name}`}
                    aria-expanded={mode === "edit"}
                    onClick={() =>
                      setOpen(mode === "edit" ? null : { kind: "edit", id: category.id })
                    }
                    className="button"
                  >
                    Edit
                  </button>
                  {!category.is_fallback && (
                    <button
                      aria-label={`Delete ${category.name}`}
                      onClick={() => setOpen({ kind: "delete", id: category.id })}
                      className="button text-danger"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </div>
              {mode === "edit" && <CategoryForm category={category} onDone={close} />}
              {mode === "delete" && (
                <div className="flex flex-wrap items-center gap-3 pb-4">
                  <p className="basis-full">
                    Delete {category.name}? Stories that are only in this category move to{" "}
                    {fallback}.
                  </p>
                  <button
                    autoFocus
                    disabled={pending}
                    onClick={() => run(() => removeCategory(category.id))}
                    className="button text-danger"
                  >
                    Delete category
                  </button>
                  <button onClick={close} className="button">
                    Keep it
                  </button>
                </div>
              )}
            </li>
          );
        })}
      </ul>

      <section className="mt-6">
        <h2 className="text-xl font-semibold">Sort recent stories again</h2>
        <p className="mt-1 max-w-[65ch]">
          This happens by itself after a change. Use it if some stories ended up in the wrong place.
        </p>
        {!status.running && status.last_updated !== null && (
          <p className="mt-1 text-muted">
            Last time, {status.last_updated} stories were sorted.
            {status.last_failed
              ? ` ${status.last_failed} kept their old categories because the AI did not give a usable answer. Check the API log for the reason.`
              : ""}
          </p>
        )}
        <button
          disabled={pending || status.running}
          onClick={() => run(resortStories)}
          className="button mt-3"
        >
          {status.running ? "Sorting…" : "Sort again"}
        </button>
      </section>
    </>
  );
}
