import { motion } from "motion/react";
import { memo, useId } from "react";

import type { Bowl } from "../lib/api";
import { lookOf, shade, steady } from "../lib/look";

/** What is inside one bowl, drawn in a circle of radius 46 around 0,0. */
export const Food = memo(function Food({
  food,
  section,
  small = false,
}: {
  food: string;
  section: string | null;
  /** Fewer, larger pieces, for a bowl too small to show more. */
  small?: boolean;
}) {
  const { texture, color } = lookOf(food, section);
  const next = steady(food);
  const base = <circle r="46" fill={shade(color, texture === "liquid" ? 0 : -0.22)} />;

  if (texture === "liquid") {
    return (
      <g>
        {base}
        <ellipse cx="-6" cy="-10" rx="30" ry="22" fill={shade(color, 0.22)} opacity="0.55" />
        <path
          d="M-30 -14 A 34 34 0 0 1 6 -33"
          fill="none"
          stroke="white"
          strokeWidth="4"
          strokeLinecap="round"
          opacity="0.7"
        />
      </g>
    );
  }
  if (texture === "powder") {
    return (
      <g>
        {base}
        <circle r="38" cx="-2" cy="-2" fill={shade(color, -0.08)} />
        <circle r="28" cx="-5" cy="-6" fill={color} />
        <circle r="14" cx="-9" cy="-11" fill={shade(color, 0.22)} />
        {Array.from({ length: small ? 10 : 34 }, (_, i) => {
          const [x, y] = inside(next, 42);
          return <circle key={i} cx={x} cy={y} r="1.3" fill={shade(color, next() > 0.5 ? 0.35 : -0.35)} />;
        })}
      </g>
    );
  }

  const count = (small ? { leaf: 12, grain: 30, round: 14, piece: 11 } : { leaf: 30, grain: 92, round: 34, piece: 26 })[
    texture
  ];
  const grow = small ? " scale(1.6)" : "";
  return (
    <g>
      {base}
      {Array.from({ length: count }, (_, i) => {
        const [x, y] = inside(next, texture === "grain" ? 42 : 36);
        const turn = Math.round(next() * 360);
        const fill = shade(color, next() * 0.42 - 0.18);
        const at = `translate(${x} ${y}) rotate(${turn})${grow}`;
        if (texture === "leaf") {
          return (
            <g key={i} transform={at}>
              <path d="M-12 0 Q 0 -9 12 0 Q 0 9 -12 0" fill={fill} />
              <path d="M-10 0 H 10" stroke={shade(color, -0.35)} strokeWidth="0.9" opacity="0.6" />
            </g>
          );
        }
        if (texture === "grain") {
          return (
            <ellipse key={i} transform={at} rx="5.4" ry="3" fill={fill} stroke={shade(color, -0.4)} strokeWidth="0.5" />
          );
        }
        if (texture === "round") {
          return (
            <g key={i} transform={`translate(${x} ${y})${grow}`}>
              <circle r="8" fill={fill} stroke={shade(color, -0.35)} strokeWidth="0.6" />
              <circle cx="-2.4" cy="-2.6" r="2.2" fill={shade(color, 0.55)} opacity="0.7" />
            </g>
          );
        }
        return (
          <rect
            key={i}
            transform={at}
            x="-9"
            y="-7.5"
            width="18"
            height="15"
            rx="4"
            fill={fill}
            stroke={shade(color, -0.3)}
            strokeWidth="0.8"
          />
        );
      })}
    </g>
  );
});

/** One loose piece of a food, about 24 across. */
export function Bit({ food, section }: { food: string; section: string | null }) {
  const { texture, color } = lookOf(food, section);
  const dark = shade(color, -0.35);
  if (texture === "leaf")
    return (
      <>
        <path d="M-13 0 Q 0 -11 13 0 Q 0 11 -13 0" fill={color} />
        <path d="M-13 0 Q 0 -11 13 0" fill={shade(color, 0.16)} />
        <path d="M-15 0 H 11" stroke={dark} strokeWidth="1" strokeLinecap="round" />
      </>
    );
  if (texture === "piece")
    return (
      <>
        <rect x="-10" y="-8" width="20" height="18" rx="4.5" fill={dark} />
        <rect x="-10" y="-10" width="20" height="17" rx="4.5" fill={color} />
        <path d="M-6 -6 H 2" stroke={shade(color, 0.5)} strokeWidth="2" strokeLinecap="round" />
      </>
    );
  if (texture === "round" || texture === "liquid")
    return (
      <>
        <circle r="10" fill={color} />
        <path
          d="M-6 -2 A 7 7 0 0 1 0 -7"
          fill="none"
          stroke={shade(color, 0.6)}
          strokeWidth="2"
          strokeLinecap="round"
        />
      </>
    );
  const specks = [
    [-7, -4],
    [3, -8],
    [7, 3],
    [-2, 3],
    [-8, 7],
    [4, 10],
  ] as const;
  return specks.map(([x, y], i) =>
    texture === "grain" ? (
      <ellipse
        key={i}
        cx={x}
        cy={y}
        rx="4.4"
        ry="2.5"
        fill={shade(color, i % 2 ? 0.12 : -0.08)}
        transform={`rotate(${i * 57} ${x} ${y})`}
      />
    ) : (
      <circle key={i} cx={x} cy={y} r={1.4 + (i % 3)} fill={shade(color, i % 2 ? 0.15 : 0)} />
    ),
  );
}

/** How many of the next seven days it should last. Always an estimate. */
export function DaysLeft({ days }: { days: number }) {
  const share = Math.max(days, 0.35) / 7;
  const color = days <= 1 ? "#d8452e" : days <= 3 ? "#dd9a0c" : "#2c7536";
  return (
    <motion.circle
      r="57"
      fill="none"
      stroke={color}
      strokeWidth="5"
      strokeLinecap="round"
      initial={{ pathLength: 0 }}
      animate={{ pathLength: share }}
      transition={{ duration: 1.1, delay: 0.5, ease: [0.22, 1, 0.36, 1] }}
      transform="rotate(-90)"
    />
  );
}

type SmallBowlProps = {
  food: string;
  section: string | null;
  have?: number;
  size?: number;
  /** Draws the ring, if it is a week or less. */
  days?: number | null;
  /** Takes the width of what it is in, instead of `size`. */
  fluid?: boolean;
};

/** A small bowl for lists: full if it is at home, dashed if it has to be bought. */
export function SmallBowl({ food, section, have = 1, size = 36, days = null, fluid = false }: SmallBowlProps) {
  return (
    <svg
      viewBox="-60 -60 120 120"
      width={fluid ? "100%" : size}
      height={fluid ? undefined : size}
      className="shrink-0"
      aria-hidden="true"
    >
      {have > 0 ? (
        <>
          <circle r="53" fill="#98a29f" />
          <Food food={food} section={section} small />
          {days !== null && days >= 0 && days <= 7 && <DaysLeft days={days} />}
        </>
      ) : (
        <circle r="49" fill="none" stroke="#5c6763" strokeWidth="5" strokeDasharray="13 12" />
      )}
    </svg>
  );
}

/** A thali seen from further away, for a list of dishes. */
export function SmallThali({ bowls, className }: { bowls: Bowl[]; className?: string }) {
  const shown = bowls.slice(0, 6);
  const id = useId();
  return (
    <svg viewBox="-150 -150 300 300" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0.2" y1="0" x2="0.8" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="1" stopColor="#aab3b0" />
        </linearGradient>
      </defs>
      <circle r="146" cy="5" fill="#000" opacity="0.25" />
      <circle r="146" fill="#8b9592" />
      <circle r="140" fill={`url(#${id})`} />
      {shown.map((bowl, i) => {
        const angle = (i / shown.length) * Math.PI * 2 - Math.PI / 2;
        const at = `translate(${round(Math.cos(angle) * 84)} ${round(Math.sin(angle) * 84)}) scale(0.74)`;
        return (
          <g key={bowl.key} transform={at}>
            {bowl.share_at_home > 0 ? (
              <>
                <circle r="53" fill="#98a29f" />
                <Food food={bowl.key} section={bowl.section} small />
              </>
            ) : (
              <circle r="47" fill="none" stroke="#4b5652" strokeWidth="4" strokeDasharray="11 10" />
            )}
          </g>
        );
      })}
    </svg>
  );
}

function inside(next: () => number, radius: number): [number, number] {
  const angle = next() * Math.PI * 2;
  const distance = Math.sqrt(next()) * radius;
  return [round(Math.cos(angle) * distance), round(Math.sin(angle) * distance)];
}

const round = (n: number) => Math.round(n * 10) / 10;
