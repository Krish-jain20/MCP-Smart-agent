import { AnimatePresence, motion, type MotionValue, useTransform } from "motion/react";

import type { Bowl } from "../lib/api";
import { lookOf } from "../lib/look";
import { Bit } from "./Food";

/** Where each piece lies: percent across and down, size in pixels, and how near it is. */
const PLACES = [
  [6, 16, 54, 1],
  [22, 7, 30, 0.5],
  [80, 6, 44, 0.8],
  [94, 19, 34, 0.5],
  [2, 42, 28, 0.4],
  [97, 46, 50, 1],
  [2, 74, 40, 0.7],
  [95, 74, 28, 0.4],
  [14, 90, 50, 1],
  [30, 100, 26, 0.4],
  [70, 100, 34, 0.6],
  [87, 91, 52, 0.9],
  [50, 4, 24, 0.3],
  [12, 30, 20, 0.3],
] as const;

type Props = { bowls: Bowl[]; x: MotionValue<number>; y: MotionValue<number> };

/** On a phone these would lie under the words. */
const WIDE_ONLY = new Set([1, 2, 9, 10, 11, 13]);

/** Pieces of the food on the thali, lying on the wall around it. They are only decoration. */
export function Scatter({ bowls, x, y }: Props) {
  const solid = bowls.filter(
    (b) => b.share_at_home > 0 && lookOf(b.key, b.section).texture !== "liquid" && !["salt", "sugar"].includes(b.key),
  );
  const foods = solid.length ? solid : bowls;
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <AnimatePresence>
        {foods.length > 0 &&
          PLACES.map((place, i) => {
            const food = foods[i % foods.length]!;
            return <Piece key={`${i}${food.key}`} index={i} place={place} food={food} x={x} y={y} />;
          })}
      </AnimatePresence>
    </div>
  );
}

function Piece({
  index,
  place,
  food,
  x,
  y,
}: { index: number; place: (typeof PLACES)[number]; food: Bowl } & Omit<Props, "bowls">) {
  const [left, top, size, near] = place;
  // Nearer pieces move further than far ones, as things do when you lean to look.
  const moveX = useTransform(x, (v) => v * near * -34);
  const moveY = useTransform(y, (v) => v * near * -34);
  return (
    <motion.div
      className={`absolute ${WIDE_ONLY.has(index) ? "max-lg:hidden" : ""}`}
      style={{ left: `${left}%`, top: `${top}%`, x: moveX, y: moveY }}
    >
      <motion.div
        // Each piece flies out from the middle, where the thali is.
        initial={{ x: (50 - left) * 6, y: (50 - top) * 6, scale: 0, rotate: -160 }}
        animate={{ x: 0, y: 0, scale: 1, rotate: 0 }}
        exit={{ scale: 0, rotate: 90, transition: { duration: 0.25 } }}
        transition={{ type: "spring", stiffness: 70, damping: 15, delay: index * 0.035 }}
      >
        <svg
          viewBox="-14 -14 28 28"
          width={size}
          height={size}
          className="drift -translate-x-1/2 -translate-y-1/2 overflow-visible"
          style={{ animationDuration: `${13 + (index % 5) * 3}s`, animationDelay: `${index * -2.3}s` }}
        >
          <Bit food={food.key} section={food.section} />
        </svg>
      </motion.div>
    </motion.div>
  );
}
