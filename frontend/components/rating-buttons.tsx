"use client";

import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useOptimistic, useState, useTransition } from "react";

import { rateStory } from "@/app/actions";
import type { Rating } from "@/lib/types";

interface Props {
  storyId: number;
  headline: string;
  rating: Rating | null;
}

const CHOICES = [
  { value: 1, Icon: ThumbsUp, label: "More like this" },
  { value: -1, Icon: ThumbsDown, label: "Less like this" },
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
    <span className="ml-auto flex items-center gap-0.5">
      {error && (
        <span role="alert" className="mr-2 text-caption text-danger">
          {error}
        </span>
      )}
      {CHOICES.map(({ value, Icon, label }) => (
        <button
          key={value}
          type="button"
          title={label}
          aria-label={`${label}: ${headline}`}
          aria-pressed={shown === value}
          disabled={pending}
          onClick={() => choose(value)}
          className="icon-button"
        >
          <Icon aria-hidden className="size-[1.125rem]" strokeWidth={1.75} />
        </button>
      ))}
    </span>
  );
}
