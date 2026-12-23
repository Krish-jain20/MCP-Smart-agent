const MEATLESS = new Set(["veg", "eggless", "jain", "vegan"]);

/** The green dot in a square that Indian food packets carry. Nothing for someone who eats meat. */
export function VegMark({ diet }: { diet: string }) {
  if (!MEATLESS.has(diet)) return null;
  return (
    <svg width="13" height="13" viewBox="0 0 13 13" className="shrink-0 text-leaf" aria-hidden="true">
      <rect x="0.9" y="0.9" width="11.2" height="11.2" rx="1.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <circle cx="6.5" cy="6.5" r="3" fill="currentColor" />
    </svg>
  );
}
