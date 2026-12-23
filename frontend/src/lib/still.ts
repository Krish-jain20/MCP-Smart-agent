import { createContext, useContext, useEffect, useState } from "react";

/** True when nothing should move: the person paused it here, or asked their device for less motion. */
export const Still = createContext(false);
export const useStill = () => useContext(Still);

const KEY = "souschef-still";
const asked = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function useStillSetting(): [boolean, () => void] {
  const [still, setStill] = useState(() => asked() || localStorage.getItem(KEY) === "yes");
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const change = () => setStill(query.matches || localStorage.getItem(KEY) === "yes");
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  return [
    still,
    () => {
      localStorage.setItem(KEY, still ? "no" : "yes");
      setStill(!still);
    },
  ];
}

/** Counts 0, 1, 2… while `running`, one step each `every` milliseconds. */
export function useTick(every: number, running: boolean): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setTick((t) => t + 1), every);
    return () => clearInterval(timer);
  }, [every, running]);
  return tick;
}
