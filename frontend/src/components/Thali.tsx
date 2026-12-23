import { animate, type JSAnimation, stagger } from "animejs";
import { useEffect, useId, useRef } from "react";

import type { Bowl } from "../lib/api";
import { Food } from "./Food";

const MOST = 8;
const ORBIT = 194;

type Props = { bowls: Bowl[]; working: boolean; children: React.ReactNode };

/**
 * A steel plate from above. Each bowl is an ingredient: full if it is at home, dashed if it has to
 * be bought. The ring shows how many of the next seven days it should last.
 *
 * The drawing is hidden from screen readers. The page lists the same facts in words.
 */
export function Thali({ bowls, working, children }: Props) {
  const plate = useRef<SVGGElement>(null);
  const turning = useRef<JSAnimation | null>(null);
  const id = useId();
  const shown = bowls.slice(0, MOST);
  const names = shown.map((b) => b.key).join();

  useEffect(() => {
    const element = plate.current;
    if (!element || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (working) {
      turning.current = animate(element, { rotate: "+=360", duration: 9000, ease: "linear", loop: true });
      return () => {
        turning.current?.pause();
        // Come to rest the short way round, so that the names end up level.
        const now = Number(/rotate\((-?[\d.]+)/.exec(element.style.transform)?.[1] ?? 0) % 360;
        animate(element, { rotate: [now, now > 180 ? 360 : 0], duration: 900, ease: "outCubic" });
      };
    }
  }, [working]);

  useEffect(() => {
    const element = plate.current;
    if (!element || !names || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    // The bowls fill one after another when the dish changes.
    const filling = animate(element.querySelectorAll(".food"), {
      scale: [0, 1],
      duration: 620,
      delay: stagger(90),
      ease: "outCubic",
    });
    return () => {
      filling.revert();
    };
  }, [names]);

  return (
    <div className="relative mx-auto aspect-square w-full max-w-[36rem]">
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
          <filter id={`${id}soft`} x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="0" dy="10" stdDeviation="10" floodColor="#1b2320" floodOpacity="0.2" />
          </filter>
        </defs>

        <circle cx="300" cy="296" r="286" fill={`url(#${id}rim)`} filter={`url(#${id}soft)`} />
        <circle cx="300" cy="296" r="274" fill={`url(#${id}plate)`} />
        {/* Turning marks, as on real spun steel. */}
        {[262, 246, 118, 108].map((r) => (
          <circle key={r} cx="300" cy="296" r={r} fill="none" stroke="#1b2320" strokeOpacity="0.07" />
        ))}

        <g ref={plate} style={{ transformOrigin: "300px 296px" }}>
          {shown.map((bowl, i) => (
            <BowlOnPlate key={bowl.key} bowl={bowl} {...place(i, shown.length)} steel={`url(#${id}bowl)`} />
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
        <div className="w-[32%] text-center">{children}</div>
      </div>
    </div>
  );
}

function place(i: number, count: number) {
  const angle = (i / count) * Math.PI * 2 - Math.PI / 2;
  return { x: 300 + Math.cos(angle) * ORBIT, y: 282 + Math.sin(angle) * ORBIT };
}

function Name({ name, x, y }: { name: string; x: number; y: number }) {
  return (
    <text y={y + 58} textAnchor="middle" className="bowl-name fill-ink" fontWeight="500" stroke="#d8dddb" strokeWidth="5" strokeLinejoin="round" paintOrder="stroke">
      {twoLines(name).map((line, n) => (
        <tspan key={n} x={x} dy="0.95em">
          {line}
        </tspan>
      ))}
    </text>
  );
}

function BowlOnPlate({ bowl, x, y, steel }: { bowl: Bowl; x: number; y: number; steel: string }) {
  const have = bowl.share_at_home;
  return (
    <g transform={`translate(${x} ${y})`}>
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
      {have > 0 && have < 1 && (
        <circle r="50" fill="none" stroke="#4b5652" strokeWidth="2.5" strokeDasharray="7 7" />
      )}
      {have > 0 && bowl.days_left !== null && bowl.days_left <= 7 && <DaysLeft days={bowl.days_left} />}
    </g>
  );
}

function DaysLeft({ days }: { days: number }) {
  const length = 2 * Math.PI * 57;
  const share = Math.max(days, 0.35) / 7;
  const color = days <= 1 ? "#b83220" : days <= 3 ? "#dd9a0c" : "#2c7536";
  return (
    <circle
      r="57"
      fill="none"
      stroke={color}
      strokeWidth="5"
      strokeLinecap="round"
      strokeDasharray={`${share * length} ${length}`}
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
