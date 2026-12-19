import type { CSSProperties } from "react";

import type { CategoryBrief } from "@/lib/types";

export const DEFAULT_COLOR = "#64748b";
/** The "All" tab, which is not a category. */
export const ALL_COLOR = "#33475b";
const DARK = "#14202b";
const LIGHT = "#ffffff";

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((start) => {
    const channel = parseInt(hex.slice(start, start + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
  const [low = 0, high = 0] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}

/** Text color that stays readable on any color the user picks. */
export function textOn(background: string): string {
  return contrast(background, LIGHT) >= contrast(background, DARK) ? LIGHT : DARK;
}

/** CSS variables for the folder-tab utility. */
export function tabStyle(color: string | null): CSSProperties {
  const tab = color ?? DEFAULT_COLOR;
  return { "--tab": tab, "--tab-text": textOn(tab) } as CSSProperties;
}

/** The open folder's color, for the top edge of the sheet. */
export function sheetColor(categories: CategoryBrief[], active?: string): string {
  if (!active) return ALL_COLOR;
  return categories.find(({ slug }) => slug === active)?.color ?? DEFAULT_COLOR;
}
