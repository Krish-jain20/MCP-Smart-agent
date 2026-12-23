import { useCallback, useEffect, useRef, useState } from "react";

export const said = (problem: unknown) =>
  problem instanceof Error ? problem.message : "That did not work. Please try again.";

/** Loads something, and again when `key` changes or on `reload`. The old answer stays until then. */
export function useLoad<T>(load: () => Promise<T>, key = "") {
  const [data, setData] = useState<T | null>(null);
  const [problem, setProblem] = useState("");
  const latest = useRef(load);
  latest.current = load;
  const turn = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const found = await latest.current();
      // A slow answer to an older question must not replace a newer one.
      if (mine !== turn.current) return;
      setData(found);
      setProblem("");
    } catch (error) {
      if (mine === turn.current) setProblem(said(error));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [key, reload]);
  useEffect(
    () => () => {
      turn.current = -1;
    },
    [],
  );
  return { data, problem, reload, setData };
}
