"use client";

import BlurText from "@/components/effects/BlurText";

/** The page heading, revealed word by word (React Bits BlurText). */
export function HeroHeadline({ text }: { text: string }) {
  return (
    <BlurText
      as="h1"
      text={text}
      animateBy="words"
      direction="bottom"
      delay={90}
      trigger="load"
      className="text-display font-semibold"
    />
  );
}
