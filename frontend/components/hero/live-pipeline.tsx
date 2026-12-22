"use client";

import { ArrowUpRight, Pause, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { CategoryDot } from "@/components/category-dot";
import DecryptedText from "@/components/effects/DecryptedText";

import { useReducedMotion } from "./use-media";

export interface PipelineStory {
  id: number;
  headline: string;
  intro: string;
  coverage: number;
  category: { name: string; color: string | null } | null;
  /** How the sources reported it, before merging: at most three. */
  reports: { source: string; headline: string }[];
}

const STAGES = ["Collect", "Summarize", "Merge", "Rank"] as const;
const STAGE_MS = 1700;
/** The last stage stays up longer, so the result can be read. */
const HOLD_MS = 4200;

/**
 * The pipeline replayed on real stories: reports arrive from their sources,
 * the AI writes one headline, duplicates merge, and the story gets its rank.
 */
export function LivePipeline({ stories }: { stories: PipelineStory[] }) {
  const reduced = useReducedMotion();
  const [index, setIndex] = useState(0);
  const [stage, setStage] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [hovered, setHovered] = useState(false);

  const moving = playing && !hovered && !reduced;
  const shown = reduced ? STAGES.length - 1 : stage;
  const story = stories[index];

  useEffect(() => {
    if (!moving) return;
    const last = stage === STAGES.length - 1;
    const timer = window.setTimeout(
      () => {
        if (!last) return setStage(stage + 1);
        setStage(0);
        setIndex((index + 1) % stories.length);
      },
      last ? HOLD_MS : STAGE_MS,
    );
    return () => window.clearTimeout(timer);
  }, [moving, stage, index, stories.length]);

  if (!story) return null;

  const pick = (next: number) => {
    setIndex(next);
    setStage(reduced ? STAGES.length - 1 : 0);
  };

  return (
    <section
      aria-label="How a story is made, shown live"
      className="relative overflow-hidden rounded-[var(--radius-lg)] border border-line bg-surface shadow-[0_1px_2px_rgb(0_0_0/0.04),0_24px_48px_-24px_rgb(0_0_0/0.18)]"
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
    >
      <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
        <p className="flex items-center gap-2 text-caption font-medium">
          <span aria-hidden className="relative flex size-2">
            <span className="absolute inset-0 rounded-full bg-ink motion-safe:animate-ping-soft" />
            <span className="relative size-2 rounded-full bg-ink" />
          </span>
          Live pipeline
        </p>
        <button
          type="button"
          onClick={() => setPlaying(!playing)}
          aria-pressed={!playing}
          className="icon-button -my-2 -mr-3"
          aria-label={playing ? "Pause the preview" : "Play the preview"}
        >
          {playing ? (
            <Pause aria-hidden className="size-4" strokeWidth={1.75} />
          ) : (
            <Play aria-hidden className="size-4" strokeWidth={1.75} />
          )}
        </button>
      </header>

      {/* Stage bar: which step of the pipeline is running. */}
      <ol aria-label="Pipeline steps" className="grid grid-cols-4 gap-2 px-5 pt-4">
        {STAGES.map((name, i) => (
          <li key={name} aria-current={i === shown ? "step" : undefined}>
            <span className="block h-0.5 overflow-hidden rounded-full bg-line">
              <span
                key={`${index}-${i}-${i === shown}`}
                className={`block h-full origin-left bg-ink transition-transform ${
                  i < shown ? "scale-x-100" : i === shown ? "" : "scale-x-0"
                }`}
                style={
                  i === shown && moving
                    ? {
                        animation: `fill ${i === STAGES.length - 1 ? HOLD_MS : STAGE_MS}ms linear both`,
                      }
                    : i === shown
                      ? { transform: "scaleX(1)" }
                      : undefined
                }
              />
            </span>
            <span
              className={`mt-2 block text-[0.75rem] font-medium transition-colors duration-300 ${
                i <= shown ? "text-ink" : "text-muted"
              }`}
            >
              {name}
            </span>
          </li>
        ))}
      </ol>

      <div className="px-5 pt-5 pb-5" key={story.id}>
        {/* 1. Collect: each source's report arrives. */}
        <p className="eyebrow">
          {story.coverage > 1 ? `${story.coverage} reports in` : "1 report in"}
        </p>
        <ul className="mt-3 space-y-2">
          {story.reports.map(({ source, headline }, i) => (
            <li
              key={`${source}-${i}`}
              className={`flex items-baseline gap-3 rounded-[var(--radius-md)] border border-line px-3 py-2 transition-all duration-500 ease-[var(--ease-out)] ${
                shown >= 2 ? "bg-fill/60 opacity-60" : "bg-surface"
              } motion-safe:animate-rise`}
              style={{ animationDelay: `${i * 160}ms` }}
            >
              <span className="w-24 shrink-0 truncate text-[0.75rem] font-medium text-muted">
                {source}
              </span>
              <span className="truncate text-caption">{headline}</span>
            </li>
          ))}
        </ul>

        {/* Connector: reports flow down into one story. */}
        <div aria-hidden className="relative mx-auto my-3 h-8 w-px overflow-hidden bg-line">
          {moving && shown < 3 && (
            <span className="absolute inset-x-0 top-0 h-2 bg-ink motion-safe:animate-flow" />
          )}
        </div>

        {/* 2–4. The story: AI headline, merged intro, rank. */}
        <article
          className={`rounded-[var(--radius-md)] border p-4 transition-all duration-500 ease-[var(--ease-out)] ${
            shown >= 1 ? "border-line-strong opacity-100" : "translate-y-1 border-line opacity-40"
          }`}
        >
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.75rem] font-medium text-muted">
            {story.category && (
              <span className="flex items-center gap-1.5 tracking-wide uppercase">
                <CategoryDot color={story.category.color} />
                {story.category.name}
              </span>
            )}
            <span>AI summary</span>
            {shown >= 2 && story.coverage > 1 && (
              <span className="motion-safe:animate-fade">{story.coverage} reports merged</span>
            )}
            {shown >= 3 && (
              <span className="ml-auto rounded-full bg-ink px-2 py-0.5 text-canvas tabular-nums motion-safe:animate-rise">
                #{index + 1} for you
              </span>
            )}
          </p>
          <h3 className="mt-2 text-headline font-semibold">
            {shown >= 1 && !reduced ? (
              <DecryptedText
                text={story.headline}
                animateOn="view"
                sequential
                revealDirection="start"
                speed={18}
                useOriginalCharsOnly
                encryptedClassName="text-muted"
              />
            ) : (
              story.headline
            )}
          </h3>
          <p
            className={`mt-2 line-clamp-3 text-caption text-muted transition-opacity duration-500 ${
              shown >= 2 ? "opacity-100" : "opacity-0"
            }`}
          >
            {story.intro}
          </p>
        </article>
      </div>

      <footer className="flex items-center justify-between gap-3 border-t border-line px-5 py-2">
        <div className="-ml-3 flex" role="group" aria-label="Choose a story">
          {stories.map(({ id, headline }, i) => (
            <button
              key={id}
              type="button"
              onClick={() => pick(i)}
              aria-label={`Show story ${i + 1}: ${headline}`}
              aria-current={i === index ? "true" : undefined}
              className="group grid size-11 place-items-center rounded-full focus-visible:outline-2 focus-visible:outline-offset-[-6px] focus-visible:outline-ink"
            >
              <span
                className={`h-1.5 rounded-full transition-all duration-300 ease-[var(--ease-out)] ${
                  i === index ? "w-5 bg-ink" : "w-1.5 bg-line-strong group-hover:bg-muted"
                }`}
              />
            </button>
          ))}
        </div>
        <Link
          href={`/story/${story.id}`}
          className="link-quiet flex items-center gap-1 text-caption"
        >
          Open story
          <ArrowUpRight aria-hidden className="size-4" strokeWidth={1.75} />
        </Link>
      </footer>
    </section>
  );
}
