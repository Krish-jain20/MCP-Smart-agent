import { memo } from "react";

import { lookOf, shade, steady } from "../lib/look";

/** What is inside one bowl, drawn in a circle of radius 46 around 0,0. */
export const Food = memo(function Food({ food, section }: { food: string; section: string | null }) {
  const { texture, color } = lookOf(food, section);
  const next = steady(food);
  const base = <circle r="46" fill={shade(color, texture === "liquid" ? 0 : -0.22)} />;

  if (texture === "liquid") {
    return (
      <g>
        {base}
        <ellipse cx="-6" cy="-10" rx="30" ry="22" fill={shade(color, 0.22)} opacity="0.55" />
        <path d="M-30 -14 A 34 34 0 0 1 6 -33" fill="none" stroke="white" strokeWidth="4" strokeLinecap="round" opacity="0.7" />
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
        {Array.from({ length: 34 }, (_, i) => {
          const [x, y] = inside(next, 42);
          return <circle key={i} cx={x} cy={y} r="1.3" fill={shade(color, next() > 0.5 ? 0.35 : -0.35)} />;
        })}
      </g>
    );
  }

  const count = { leaf: 30, grain: 92, round: 34, piece: 26 }[texture];
  return (
    <g>
      {base}
      {Array.from({ length: count }, (_, i) => {
        const [x, y] = inside(next, texture === "grain" ? 42 : 36);
        const turn = Math.round(next() * 360);
        const fill = shade(color, next() * 0.42 - 0.18);
        const at = `translate(${x} ${y}) rotate(${turn})`;
        if (texture === "leaf") {
          return (
            <g key={i} transform={at}>
              <path d="M-12 0 Q 0 -9 12 0 Q 0 9 -12 0" fill={fill} />
              <path d="M-10 0 H 10" stroke={shade(color, -0.35)} strokeWidth="0.9" opacity="0.6" />
            </g>
          );
        }
        if (texture === "grain") {
          return <ellipse key={i} transform={at} rx="5.4" ry="3" fill={fill} stroke={shade(color, -0.4)} strokeWidth="0.5" />;
        }
        if (texture === "round") {
          return (
            <g key={i} transform={`translate(${x} ${y})`}>
              <circle r="8" fill={fill} stroke={shade(color, -0.35)} strokeWidth="0.6" />
              <circle cx="-2.4" cy="-2.6" r="2.2" fill={shade(color, 0.55)} opacity="0.7" />
            </g>
          );
        }
        return (
          <rect key={i} transform={at} x="-9" y="-7.5" width="18" height="15" rx="4" fill={fill} stroke={shade(color, -0.3)} strokeWidth="0.8" />
        );
      })}
    </g>
  );
});

function inside(next: () => number, radius: number): [number, number] {
  const angle = next() * Math.PI * 2;
  const distance = Math.sqrt(next()) * radius;
  return [round(Math.cos(angle) * distance), round(Math.sin(angle) * distance)];
}

const round = (n: number) => Math.round(n * 10) / 10;
