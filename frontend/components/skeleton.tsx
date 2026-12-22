/** Placeholder stories while a page loads: same rhythm as the real list, so nothing jumps. */
export function StorySkeletons({ count = 4 }: { count?: number }) {
  return (
    <div aria-hidden className="divide-y divide-line">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="py-7">
          <div className="skeleton h-3 w-28" />
          <div className="skeleton mt-4 h-6 w-4/5" />
          <div className="skeleton mt-3 h-4 w-full" />
          <div className="skeleton mt-2 h-4 w-2/3" />
        </div>
      ))}
    </div>
  );
}

/** Announced once, so screen readers know the page is busy. */
export function LoadingLabel({ children }: { children: string }) {
  return (
    <p role="status" className="sr-only">
      {children}
    </p>
  );
}
