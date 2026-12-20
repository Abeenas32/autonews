"use client";

import { useOptimistic, useState, useTransition } from "react";

import { rateStory } from "@/app/actions";
import type { Rating } from "@/lib/types";

interface Props {
  storyId: number;
  headline: string;
  rating: Rating | null;
}

const CHOICES = [
  { value: 1, icon: "👍", label: "More like this" },
  { value: -1, icon: "👎", label: "Less like this" },
] as const;

/** Clicking the chosen button again removes the rating. */
export function RatingButtons({ storyId, headline, rating }: Props) {
  const [shown, setShown] = useOptimistic(rating);
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();

  function choose(value: Rating) {
    const next = shown === value ? null : value;
    startTransition(async () => {
      setShown(next);
      const result = await rateStory(storyId, next);
      setError(result.ok ? undefined : result.error);
    });
  }

  return (
    <span className="ml-auto flex items-center gap-1">
      {error && (
        <span role="alert" className="text-danger">
          {error}
        </span>
      )}
      {CHOICES.map(({ value, icon, label }) => (
        <button
          key={value}
          type="button"
          title={label}
          aria-label={`${label}: ${headline}`}
          aria-pressed={shown === value}
          disabled={pending}
          onClick={() => choose(value)}
          className="size-10 rounded-md border border-transparent opacity-60 hover:border-muted hover:opacity-100 aria-pressed:border-ink aria-pressed:bg-drawer aria-pressed:opacity-100"
        >
          <span aria-hidden>{icon}</span>
        </button>
      ))}
    </span>
  );
}
