"use client";

import { ArrowDown, ArrowUp, Plus } from "lucide-react";
import { useState, useTransition } from "react";

import { removeCategory, reorderCategories, resortStories } from "@/app/actions";
import { CategoryDot } from "@/components/category-dot";
import { CategoryForm } from "@/components/category-form";
import { ErrorText } from "@/components/notice";
import { PageTitle } from "@/components/page-title";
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
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <PageTitle eyebrow="Your tabs" title="Categories">
          These are your tabs, in this order. When you add or change one, stories from the last 7
          days are sorted again.
        </PageTitle>
        {open?.kind !== "add" && (
          <button onClick={() => setOpen({ kind: "add" })} className="button button-primary">
            <Plus aria-hidden className="size-4" strokeWidth={2} />
            Add category
          </button>
        )}
      </div>
      <div className="mt-3">
        <ErrorText>{error}</ErrorText>
      </div>

      {open?.kind === "add" && (
        <div className="animate-rise mt-6 rounded-lg border border-line bg-surface px-5">
          <CategoryForm onDone={close} />
        </div>
      )}

      <ul className="mt-8 divide-y divide-line border-y border-line">
        {categories.map((category, index) => {
          const mode = open && "id" in open && open.id === category.id ? open.kind : null;
          return (
            <li key={category.id}>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 py-4">
                <CategoryDot color={category.color} />
                <div className="min-w-0 flex-1 basis-52">
                  <h2 className="text-headline font-semibold">
                    {category.name}
                    {!category.enabled && (
                      <span className="eyebrow ml-2.5 align-middle">Hidden</span>
                    )}
                  </h2>
                  {category.description && (
                    <p className="text-caption text-muted">{category.description}</p>
                  )}
                </div>
                <div className="flex items-center gap-1">
                  <button
                    aria-label={`Move ${category.name} up`}
                    title="Move up"
                    disabled={pending || index === 0}
                    onClick={() => move(index, index - 1)}
                    className="icon-button"
                  >
                    <ArrowUp aria-hidden className="size-[1.125rem]" strokeWidth={1.75} />
                  </button>
                  <button
                    aria-label={`Move ${category.name} down`}
                    title="Move down"
                    disabled={pending || index === categories.length - 1}
                    onClick={() => move(index, index + 1)}
                    className="icon-button"
                  >
                    <ArrowDown aria-hidden className="size-[1.125rem]" strokeWidth={1.75} />
                  </button>
                  <button
                    aria-label={`Edit ${category.name}`}
                    aria-expanded={mode === "edit"}
                    onClick={() =>
                      setOpen(mode === "edit" ? null : { kind: "edit", id: category.id })
                    }
                    className="button button-quiet"
                  >
                    Edit
                  </button>
                  {!category.is_fallback && (
                    <button
                      aria-label={`Delete ${category.name}`}
                      onClick={() => setOpen({ kind: "delete", id: category.id })}
                      className="button button-quiet button-danger"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </div>
              {mode === "edit" && <CategoryForm category={category} onDone={close} />}
              {mode === "delete" && (
                <div
                  role="group"
                  aria-label={`Delete ${category.name}?`}
                  className="animate-rise mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-line bg-surface p-4"
                >
                  <p className="basis-full">
                    Delete {category.name}? Stories that are only in this category move to{" "}
                    {fallback}.
                  </p>
                  <button
                    autoFocus
                    disabled={pending}
                    onClick={() => run(() => removeCategory(category.id))}
                    className="button button-danger"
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

      <section className="mt-14">
        <h2 className="text-headline font-semibold">Sort recent stories again</h2>
        <p className="mt-1 max-w-[60ch] text-muted">
          This happens by itself after a change. Use it if some stories ended up in the wrong place.
        </p>
        {!status.running && status.last_updated !== null && (
          <p className="mt-2 text-caption text-muted">
            Last time, {status.last_updated} stories were sorted.
            {status.last_failed
              ? ` ${status.last_failed} kept their old categories because the AI did not give a usable answer. Check the API log for the reason.`
              : ""}
          </p>
        )}
        <button
          disabled={pending || status.running}
          onClick={() => run(resortStories)}
          className="button mt-5"
        >
          {status.running ? "Sorting…" : "Sort again"}
        </button>
      </section>
    </>
  );
}
