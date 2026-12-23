import { animate, type JSAnimation, stagger } from "animejs";
import { motion, type MotionValue, useTransform } from "motion/react";
import { useEffect, useId, useRef } from "react";

import type { Bowl } from "../lib/api";
import { useStill } from "../lib/still";
import { Food } from "./Food";

const MOST = 8;
const ORBIT = 194;

export const onPlate = (bowls: Bowl[]) => bowls.slice(0, MOST);

type Props = {
  bowls: Bowl[];
  working: boolean;
  /** Goes up by one with each thing the agent does, and the bowls hop once. */
  beat: number;
  /** How the last check went. It is drawn round the rim. */
  passed: boolean | null;
  focus: string | null;
  onFocus: (key: string | null) => void;
  /** Where the pointer is, from -1 to 1. The plate leans and its shine moves. */
  x: MotionValue<number>;
  y: MotionValue<number>;
  children: React.ReactNode;
};

/**
 * A steel plate from above. Each bowl is an ingredient: full if it is at home, dashed if it has to
 * be bought. The ring shows how many of the next seven days it should last.
 *
 * The drawing is hidden from screen readers. The page lists the same facts in words.
 */
export function Thali({ bowls, working, beat, passed, focus, onFocus, x, y, children }: Props) {
  const still = useStill();
  const leanX = useTransform(y, (v) => v * -7);
  const leanY = useTransform(x, (v) => v * 7);
  const shineX = useTransform(x, (v) => v * 130);
  const shineY = useTransform(y, (v) => v * 130);
  const plate = useRef<SVGGElement>(null);
  const turning = useRef<JSAnimation | null>(null);
  const id = useId();
  const shown = onPlate(bowls);
  const names = shown.map((b) => b.key).join();

  useEffect(() => {
    const element = plate.current;
    if (!element || still) return;
    if (working) {
      turning.current = animate(element, { rotate: "+=360", duration: 9000, ease: "linear", loop: true });
      return () => {
        turning.current?.pause();
        // Come to rest the short way round, so that the names end up level.
        const now = Number(/rotate\((-?[\d.]+)/.exec(element.style.transform)?.[1] ?? 0) % 360;
        animate(element, { rotate: [now, now > 180 ? 360 : 0], duration: 900, ease: "outCubic" });
      };
    }
  }, [working, still]);

  useEffect(() => {
    const element = plate.current;
    if (!element || !names || still) return;
    // The bowls fill one after another when the dish changes.
    const filling = animate(element.querySelectorAll(".food"), {
      scale: [0, 1],
      rotate: [-70, 0],
      duration: 800,
      delay: stagger(80),
      ease: "outBack(1.5)",
    });
    return () => {
      filling.revert();
    };
  }, [names, still]);

  useEffect(() => {
    const element = plate.current;
    if (!element || !beat || still) return;
    const hopping = animate(element.querySelectorAll(".hop"), {
      scale: [1, 1.14, 1],
      duration: 520,
      delay: stagger(45),
      ease: "inOutQuad",
    });
    return () => {
      hopping.revert();
    };
  }, [beat, still]);

  return (
    <motion.div
      className="relative mx-auto aspect-square w-full max-w-[min(38rem,calc(100dvh-13rem))]"
      style={{ rotateX: leanX, rotateY: leanY, transformPerspective: 1100 }}
    >
      <svg viewBox="0 0 600 600" className="block size-full overflow-visible" aria-hidden="true">
        <defs>
          <radialGradient id={`${id}plate`} cx="38%" cy="30%" r="80%">
            <stop offset="0" stopColor="#f6f8f7" />
            <stop offset="0.55" stopColor="#d5dad8" />
            <stop offset="1" stopColor="#a9b1ae" />
          </radialGradient>
          <linearGradient id={`${id}rim`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffffff" />
            <stop offset="0.45" stopColor="#b4bcb9" />
            <stop offset="1" stopColor="#7e8885" />
          </linearGradient>
          <linearGradient id={`${id}bowl`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#8d9794" />
            <stop offset="0.5" stopColor="#dfe4e2" />
            <stop offset="1" stopColor="#ffffff" />
          </linearGradient>
          <radialGradient id={`${id}shine`}>
            <stop offset="0" stopColor="#ffffff" stopOpacity="0.75" />
            <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
          </radialGradient>
          <clipPath id={`${id}clip`}>
            <circle cx="300" cy="296" r="274" />
          </clipPath>
          <filter id={`${id}soft`} x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="0" dy="16" stdDeviation="16" floodColor="#000000" floodOpacity="0.38" />
          </filter>
        </defs>

        <circle cx="300" cy="296" r="286" fill={`url(#${id}rim)`} filter={`url(#${id}soft)`} />
        <circle cx="300" cy="296" r="274" fill={`url(#${id}plate)`} />
        <g clipPath={`url(#${id}clip)`}>
          <motion.circle cx="215" cy="190" r="190" fill={`url(#${id}shine)`} style={{ x: shineX, y: shineY }} />
        </g>
        {passed !== null && (
          <motion.circle
            key={`${beat}${passed}`}
            cx="300"
            cy="296"
            r="280"
            fill="none"
            stroke={passed ? "#3f9a4c" : "#e2492f"}
            strokeWidth="9"
            strokeLinecap="round"
            transform="rotate(-90 300 296)"
            initial={{ pathLength: 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: 0.8, ease: "easeOut" }}
          />
        )}
        {/* Turning marks, as on real spun steel. */}
        {[262, 246, 118, 108].map((r) => (
          <circle key={r} cx="300" cy="296" r={r} fill="none" stroke="#1b2320" strokeOpacity="0.07" />
        ))}

        <g ref={plate} style={{ transformOrigin: "300px 296px" }}>
          {shown.map((bowl, i) => (
            <g
              key={bowl.key}
              transform={`translate(${place(i, shown.length).x} ${place(i, shown.length).y})`}
              onPointerEnter={() => onFocus(bowl.key)}
              onPointerLeave={() => onFocus(null)}
            >
              <g className="bowl" data-on={focus === bowl.key && !working ? "" : undefined}>
                <g className="hop">
                  <BowlOnPlate bowl={bowl} steel={`url(#${id}bowl)`} />
                </g>
              </g>
            </g>
          ))}
          {/* Names go on last, so that no bowl or ring covers one. */}
          <g className="transition-opacity duration-200" opacity={working ? 0 : 1}>
            {shown.map((bowl, i) => (
              <Name key={bowl.key} name={bowl.name} {...place(i, shown.length)} />
            ))}
          </g>
        </g>
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <div className="w-[34%] text-center">{children}</div>
      </div>
    </motion.div>
  );
}

function place(i: number, count: number) {
  const angle = (i / count) * Math.PI * 2 - Math.PI / 2;
  return { x: 300 + Math.cos(angle) * ORBIT, y: 282 + Math.sin(angle) * ORBIT };
}

function Name({ name, x, y }: { name: string; x: number; y: number }) {
  return (
    <text
      y={y + 58}
      textAnchor="middle"
      className="bowl-name fill-ink"
      fontWeight="500"
      stroke="#dfe4e2"
      strokeWidth="5"
      strokeLinejoin="round"
      paintOrder="stroke"
    >
      {twoLines(name).map((line, n) => (
        <tspan key={n} x={x} dy="0.95em">
          {line}
        </tspan>
      ))}
    </text>
  );
}

function BowlOnPlate({ bowl, steel }: { bowl: Bowl; steel: string }) {
  const have = bowl.share_at_home;
  return (
    <g>
      {have > 0 ? (
        <>
          <circle r="54" cy="3" fill="#1b2320" opacity="0.16" />
          <circle r="53" fill={steel} />
          <circle r="47" fill="#8f9996" />
          {/* A bowl that is only partly enough is only partly filled. */}
          <g transform={`scale(${have === 1 ? 1 : 0.45 + have * 0.45})`}>
            <g className="food">
              <Food food={bowl.key} section={bowl.section} />
            </g>
          </g>
          <circle r="46" fill="none" stroke="#1b2320" strokeOpacity="0.22" strokeWidth="2.5" />
        </>
      ) : (
        <circle r="50" fill="#1b2320" fillOpacity="0.04" stroke="#4b5652" strokeWidth="2.5" strokeDasharray="7 7" />
      )}
      {have > 0 && have < 1 && <circle r="50" fill="none" stroke="#4b5652" strokeWidth="2.5" strokeDasharray="7 7" />}
      {have > 0 && bowl.days_left !== null && bowl.days_left <= 7 && <DaysLeft days={bowl.days_left} />}
    </g>
  );
}

function DaysLeft({ days }: { days: number }) {
  const share = Math.max(days, 0.35) / 7;
  const color = days <= 1 ? "#b83220" : days <= 3 ? "#dd9a0c" : "#2c7536";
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

/** "Split yellow moong dal" takes two short lines. "Rice, short or medium grain" is just rice. */
export function twoLines(name: string): string[] {
  const words = name.split(/[,(]/)[0]!.trim().split(" ");
  const lines = [""];
  for (const word of words) {
    const last = lines.length - 1;
    if (!lines[last] || (lines[last] + word).length < 13) lines[last] = `${lines[last]} ${word}`.trim();
    else lines.push(word);
  }
  return lines.length > 2 ? [lines[0]!, `${lines[1]}…`] : lines;
}
