"use client";

import { FileText, Layers, ListOrdered, Rss } from "lucide-react";
import type { CSSProperties } from "react";

import SpotlightCard from "@/components/effects/SpotlightCard";

import { useDarkMode } from "./use-media";

const STEPS = [
  {
    Icon: Rss,
    title: "Collect",
    text: "Reads your news feeds every few hours, politely and only through RSS.",
  },
  {
    Icon: FileText,
    title: "Summarize",
    text: "An AI writes a plain headline and a 2–3 line intro, and sorts it into your categories.",
  },
  {
    Icon: Layers,
    title: "Merge",
    text: "Reports of the same event become one story, with every source a click away.",
  },
  {
    Icon: ListOrdered,
    title: "Rank for you",
    text: "Every like and dislike teaches it what you care about, so the best stories rise first.",
  },
] as const;

/** The four pipeline steps as cards that light up under the pointer (React Bits SpotlightCard). */
export function HowItWorks() {
  const dark = useDarkMode();
  return (
    <section aria-labelledby="how" className="mt-12">
      <h2 id="how" className="eyebrow">
        How it works
      </h2>
      <ol className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map(({ Icon, title, text }, index) => (
          <li key={title} className="stagger" style={{ "--i": index } as CSSProperties}>
            <SpotlightCard
              theme={dark ? "dark" : "light"}
              spotlightSize={220}
              className="h-full !rounded-[var(--radius-lg)] !p-5"
              style={
                {
                  "--spotlight-card-surface": "var(--surface)",
                  "--spotlight-card-border": "var(--line)",
                } as CSSProperties
              }
            >
              <div className="flex items-center justify-between">
                <span className="grid size-9 place-items-center rounded-full border border-line-strong">
                  <Icon aria-hidden className="size-4" strokeWidth={1.75} />
                </span>
                <span className="text-caption font-medium text-muted tabular-nums">
                  0{index + 1}
                </span>
              </div>
              <h3 className="mt-4 font-semibold">{title}</h3>
              <p className="mt-1 text-caption text-muted">{text}</p>
            </SpotlightCard>
          </li>
        ))}
      </ol>
    </section>
  );
}
