import type { ReactNode } from "react";

import { Rising } from "./Moving";
import { PhoneHeader, useWall } from "./Shell";
import type { Wall } from "../lib/look";

type Props = {
  wall: Wall;
  title: string;
  /** The coloured side: what matters most here, at a glance. */
  panel: ReactNode;
  children: ReactNode;
};

/** A coloured wall with the summary, and a quiet side with the list. */
export function Page({ wall, title, panel, children }: Props) {
  useWall(wall);
  return (
    <div className="grid min-h-dvh grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section className="flex flex-col bg-wall px-4 pb-8 text-white sm:px-8 lg:sticky lg:top-0 lg:h-dvh lg:overflow-y-auto lg:p-10">
        <PhoneHeader />
        <h1 className="title mt-4 text-4xl leading-tight sm:text-5xl lg:mt-6">
          <Rising text={title} />
        </h1>
        {panel}
      </section>
      <section className="mx-auto w-full max-w-[54rem] px-4 pt-8 pb-28 sm:px-8 lg:px-12 lg:pt-12" aria-label="Details">
        {children}
      </section>
    </div>
  );
}

export function Problem({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="rounded-2xl border border-line bg-card p-5">
      <p>{message}</p>
      <button type="button" onClick={onRetry} className="button-quiet mt-4">
        Try again
      </button>
    </div>
  );
}

/** Grey rows in the shape of what is coming. */
export function Loading({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status">
      <span className="sr-only">Loading</span>
      <div className="space-y-2" aria-hidden="true">
        {Array.from({ length: rows }, (_, i) => (
          <div key={i} className="h-16 rounded-2xl bg-card" style={{ opacity: 1 - i / (rows + 1) }} />
        ))}
      </div>
    </div>
  );
}
