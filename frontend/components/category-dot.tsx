import { DEFAULT_COLOR } from "@/lib/color";

/** The user's category color, as a small marker beside its name. */
export function CategoryDot({ color }: { color: string | null }) {
  return (
    <span
      aria-hidden
      className="inline-block size-2 shrink-0 rounded-full"
      style={{ background: color ?? DEFAULT_COLOR }}
    />
  );
}
