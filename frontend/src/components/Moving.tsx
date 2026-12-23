import { animate, motion } from "motion/react";
import { useEffect, useState } from "react";

import { useStill, useTick } from "../lib/still";

const SPRING = { type: "spring", stiffness: 260, damping: 24 } as const;

/** A heading whose words rise into place one after another. */
export function Rising({ text, delay = 0 }: { text: string; delay?: number }) {
  return (
    <>
      <span className="sr-only">{text}</span>
      <span aria-hidden="true">
        {text.split(" ").map((word, i) => (
          <span key={`${text}${i}`} className="inline-block overflow-hidden pb-[0.15em] -mb-[0.15em] align-bottom">
            <motion.span
              className="inline-block whitespace-pre"
              initial={{ y: "110%" }}
              animate={{ y: 0 }}
              transition={{ ...SPRING, delay: delay + i * 0.05 }}
            >
              {`${word} `}
            </motion.span>
          </span>
        ))}
      </span>
    </>
  );
}

/** A number that counts up to its value, and on to the next one when it changes. */
export function Count({ to, format = String }: { to: number; format?: (n: number) => string }) {
  const still = useStill();
  const [shown, setShown] = useState(still ? to : 0);
  useEffect(() => {
    if (still) return setShown(to);
    const counting = animate(0, to, {
      duration: 0.9,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (n) => setShown(Math.round(n)),
    });
    return () => counting.stop();
  }, [to, still]);
  return (
    <>
      <span className="sr-only">{format(to)}</span>
      <span aria-hidden="true">{format(shown)}</span>
    </>
  );
}

/** Seconds since this appeared. */
export function Timer() {
  const [start] = useState(() => performance.now());
  useTick(250, true);
  return <>{Math.floor((performance.now() - start) / 1000)} s</>;
}
