import "@testing-library/jest-dom/vitest";

// jsdom has no layout, so nothing ever comes into view.
globalThis.IntersectionObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof IntersectionObserver;
