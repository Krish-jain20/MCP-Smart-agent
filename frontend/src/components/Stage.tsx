import { AnimatePresence, motion, useSpring } from "motion/react";
import { type Ref, useState } from "react";

import type { Bowl } from "../lib/api";
import { useStill, useTick } from "../lib/still";
import { daysLeft, useBy } from "../lib/words";
import { PhoneHeader } from "./Shell";
import { Scatter } from "./Scatter";
import { onPlate, Thali } from "./Thali";

type Props = {
  ref?: Ref<HTMLElement>;
  bowls: Bowl[];
  /** For the middle of the thali. */
  title: string;
  below?: string;
  /** The dish on the thali, or nothing if it shows food to use soon. */
  dish: string | null;
  working?: boolean;
  beat?: number;
  passed?: boolean | null;
};

/** The painted wall with the thali on it. */
export function Stage({ ref, bowls, title, below = "", dish, working = false, beat = 0, passed = null }: Props) {
  const still = useStill();
  // Before a dish is chosen the middle of the thali names one bowl after another. Pointing at a bowl
  // names that one instead.
  const [pointed, setPointed] = useState<string | null>(null);
  const plate = onPlate(bowls);
  const touring = !still && !working && !dish && !pointed && plate.length > 0;
  const tour = useTick(2800, touring);
  const named = working
    ? undefined
    : (plate.find((b) => b.key === pointed) ?? (touring && tour > 0 ? plate[(tour - 1) % plate.length] : undefined));

  const x = useSpring(0, { stiffness: 90, damping: 18 });
  const y = useSpring(0, { stiffness: 90, damping: 18 });
  function lean(event: React.PointerEvent<HTMLElement>) {
    if (still || event.pointerType !== "mouse") return;
    const box = event.currentTarget.getBoundingClientRect();
    x.set(((event.clientX - box.left) / box.width) * 2 - 1);
    y.set(((event.clientY - box.top) / box.height) * 2 - 1);
  }

  const middle = named
    ? {
        title: named.name.split(/[,(]/)[0]!,
        below: named.share_at_home > 0 ? useBy(named.days_left) : "to buy",
      }
    : { title, below };

  return (
    <section
      ref={ref}
      className="relative flex flex-col overflow-hidden bg-wall px-4 pb-6 text-white sm:px-8 lg:sticky lg:top-0 lg:h-dvh lg:py-6"
      aria-label="On the thali"
      onPointerMove={lean}
      onPointerLeave={() => {
        x.set(0);
        y.set(0);
      }}
    >
      <Scatter bowls={plate} x={x} y={y} />
      <PhoneHeader />
      <div className="relative my-auto">
        <Thali
          bowls={bowls}
          working={working}
          beat={beat}
          passed={passed}
          focus={named?.key ?? null}
          onFocus={setPointed}
          x={x}
          y={y}
        >
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={middle.title}
              className="text-ink"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              transition={{ duration: 0.2 }}
            >
              <h2 className="title text-lg leading-tight sm:text-2xl">{middle.title}</h2>
              {middle.below && <p className="mt-1 text-sm tabular-nums text-ink-2">{middle.below}</p>}
            </motion.div>
          </AnimatePresence>
        </Thali>
        <Legend bowls={bowls} dish={dish} />
      </div>
    </section>
  );
}

/** What the drawing means, and the same facts in words. */
function Legend({ bowls, dish }: { bowls: Bowl[]; dish: string | null }) {
  if (!bowls.length) return null;
  const home = bowls.filter((b) => b.share_at_home === 1);
  const buy = bowls.filter((b) => b.share_at_home < 1);
  const rest = bowls.slice(8);
  return (
    <div className="mx-auto mt-4 max-w-[26rem] text-pretty text-center text-xs text-white/85">
      <p>Full bowl: at home. {dish && "Dashed: to buy. "}Ring: days left out of 7, an estimate</p>
      {rest.length > 0 && (
        <p className="mt-1">
          Also {dish ? "needed" : "to use"}: {rest.map((b) => b.name).join(", ")}
        </p>
      )}
      <div className="sr-only">
        <h3>{dish ? `Ingredients for ${dish}` : "Food to use soon"}</h3>
        <ul>
          {[...buy, ...home].map((b) => (
            <li key={b.key}>
              {b.name}: {b.share_at_home === 1 ? "at home" : b.share_at_home > 0 ? "some at home, buy more" : "to buy"}
              {b.share_at_home > 0 &&
                b.days_left !== null &&
                b.days_left <= 7 &&
                `, ${daysLeft(b.days_left)} left, an estimate`}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
