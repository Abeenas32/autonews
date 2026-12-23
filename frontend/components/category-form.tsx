"use client";

import { type FormEvent, useId, useState, useTransition } from "react";

import { saveCategory } from "@/app/actions";
import { ErrorText } from "@/components/notice";
import { DEFAULT_COLOR } from "@/lib/color";
import { parseKeywords } from "@/lib/format";
import type { Category } from "@/lib/types";

interface Props {
  /** Leave out to add a new category. */
  category?: Category;
  onDone: () => void;
}

export function CategoryForm({ category, onDone }: Props) {
  const id = useId();
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();

  // onSubmit instead of a form action: React clears a form after its action,
  // and the user's text must survive an error.
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "");
    startTransition(async () => {
      const result = await saveCategory(category?.id ?? null, {
        name: text("name"),
        description: text("description"),
        keywords: parseKeywords(text("keywords")),
        color: text("color"),
        ...(category && !category.is_fallback ? { enabled: data.has("enabled") } : {}),
      });
      if (result.ok) onDone();
      else setError(result.error);
    });
  }

  return (
    <form onSubmit={submit} className="space-y-5 py-5">
      <div className="flex gap-3">
        <div className="min-w-0 flex-1">
          <label htmlFor={`${id}-name`} className="text-caption font-medium">
            Name
          </label>
          <input
            id={`${id}-name`}
            name="name"
            required
            maxLength={60}
            autoFocus
            defaultValue={category?.name}
            className="field mt-1"
          />
        </div>
        <div>
          <label htmlFor={`${id}-color`} className="text-caption font-medium">
            Tab color
          </label>
          <input
            id={`${id}-color`}
            name="color"
            type="color"
            defaultValue={category?.color ?? DEFAULT_COLOR}
            className="field mt-1 block w-20 cursor-pointer p-1.5"
          />
        </div>
      </div>
      {!category?.is_fallback && (
        <>
          <div>
            <label htmlFor={`${id}-description`} className="text-caption font-medium">
              What belongs here?
            </label>
            <p id={`${id}-description-help`} className="text-caption text-muted">
              The AI reads this when it sorts stories.
            </p>
            <textarea
              id={`${id}-description`}
              name="description"
              rows={2}
              maxLength={500}
              aria-describedby={`${id}-description-help`}
              placeholder="Cricket matches, players and tournaments"
              defaultValue={category?.description}
              className="field mt-1"
            />
          </div>
          <div>
            <label htmlFor={`${id}-keywords`} className="text-caption font-medium">
              Keywords, separated by commas
            </label>
            <input
              id={`${id}-keywords`}
              name="keywords"
              placeholder="IPL, World Cup, T20"
              defaultValue={category?.keywords.join(", ")}
              className="field mt-1"
            />
          </div>
        </>
      )}
      {category && !category.is_fallback && (
        <label className="flex items-center gap-2.5">
          <input
            type="checkbox"
            name="enabled"
            defaultChecked={category.enabled}
            className="size-5 accent-[var(--ink)]"
          />
          Show as a tab and sort stories into it
        </label>
      )}
      <ErrorText>{error}</ErrorText>
      <div className="flex gap-3">
        <button disabled={pending} className="button button-primary">
          {category ? "Save changes" : "Add category"}
        </button>
        <button type="button" onClick={onDone} className="button button-quiet">
          Cancel
        </button>
      </div>
    </form>
  );
}
