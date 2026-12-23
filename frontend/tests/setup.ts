// Browser APIs that jsdom lacks and the animated components use.

/** Media queries that match in tests; change it per test, e.g. for reduced motion. */
export const matchingMedia = new Set<string>();

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string): MediaQueryList =>
    ({
      matches: matchingMedia.has(query),
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList,
});

class StillObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return [];
  }
}
for (const name of ["IntersectionObserver", "ResizeObserver"] as const) {
  if (!(name in window))
    Object.defineProperty(window, name, { writable: true, value: StillObserver });
}
