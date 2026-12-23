import { AnimatePresence, motion } from "motion/react";

import type { Found } from "../lib/api";
import { Count, Timer } from "./Moving";

export type Step =
  | { kind: "tool"; tool: string; found?: Found }
  | { kind: "checks"; checks: Record<string, boolean> }
  | { kind: "retry" };

const DOING: Record<string, string> = {
  list_items: "Looked through the kitchen",
  expiring_soon: "Looked at what to use soon",
  search_recipes: "Searched recipes for everyone eating",
  get_recipe: "Read a recipe",
  find_substitute: "Looked for a substitute",
  get_family: "Checked who is eating",
  get_favourites: "Looked at past ratings",
  view_list: "Read the shopping list",
  estimate_cost: "Estimated the cost",
};

const NOW: Record<string, string> = {
  list_items: "Looking in the kitchen",
  expiring_soon: "Finding what to use soon",
  search_recipes: "Searching recipes",
  get_recipe: "Reading a recipe",
  find_substitute: "Finding a substitute",
  get_family: "Checking who is eating",
  get_favourites: "Remembering favourites",
  view_list: "Reading the shopping list",
  estimate_cost: "Estimating the cost",
};

/** What is happening this moment, in a few words, for the middle of the thali. */
export function nowDoing(steps: Step[]): string {
  const last = steps.at(-1);
  if (!last) return "Reading your request";
  if (last.kind === "retry") return "Choosing again";
  if (last.kind === "checks") return "Checking the dish";
  return NOW[last.tool] ?? "Choosing";
}

/** The same step several times in a row is one line with a count. */
export function grouped(steps: Step[]): { step: Step; times: number }[] {
  const groups: { step: Step; times: number }[] = [];
  for (const step of steps) {
    const last = groups.at(-1);
    if (last && step.kind === "tool" && last.step.kind === "tool" && last.step.tool === step.tool) {
      last.times++;
      last.step = step.found ? step : last.step;
    } else groups.push({ step, times: 1 });
  }
  return groups;
}

const CHECKS: Record<string, string> = {
  allergens: "Allergies",
  diet: "Diets",
  "cooked through": "Cooked through",
  time: "Time",
  budget: "Budget",
  request: "Things to leave out",
};

export function Steps({ steps, working }: { steps: Step[]; working: boolean }) {
  return (
    <ol className="space-y-2 text-sm text-ink-2" aria-live="polite" aria-label="What the agent did">
      <AnimatePresence initial={false}>
        {grouped(steps).map(({ step, times }, i) => (
          <motion.li
            key={i}
            className="flex flex-wrap items-center gap-x-3 gap-y-1"
            initial={{ opacity: 0, x: -14 }}
            animate={{ opacity: 1, x: 0 }}
          >
            {step.kind === "tool" && `${DOING[step.tool] ?? "Used a tool"}${times > 1 ? `, ${times} times` : ""}`}
            {step.kind === "tool" && step.found && <Result found={step.found} />}
            {step.kind === "retry" && (
              <motion.span
                className="font-medium text-chilli"
                animate={{ x: [0, -7, 6, -4, 2, 0] }}
                transition={{ duration: 0.5 }}
              >
                A dish did not pass, so it is choosing again
              </motion.span>
            )}
            {step.kind === "checks" && <Checks checks={step.checks} />}
          </motion.li>
        ))}
        {working && (
          <motion.li
            key="working"
            className="flex items-center gap-3 font-medium text-ink"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
          >
            {nowDoing(steps)}…
            <span className="font-normal tabular-nums text-ink-3" aria-hidden="true">
              <Timer />
            </span>
          </motion.li>
        )}
      </AnimatePresence>
    </ol>
  );
}

const UNIT: Record<string, string> = {
  search_recipes: "to choose from",
  expiring_soon: "to use soon",
  list_items: "in the kitchen",
};

function Result({ found }: { found: Found }) {
  return (
    <motion.span
      className="font-medium tabular-nums text-wall"
      initial={{ opacity: 0, scale: 0.8 }}
      animate={{ opacity: 1, scale: 1 }}
    >
      <Count to={found.count} /> {UNIT[found.tool] ?? "found"}
      {found.ruled_out > 0 && (
        <span className="font-normal text-ink-3">
          , <Count to={found.ruled_out} /> ruled out
        </span>
      )}
    </motion.span>
  );
}

function Checks({ checks }: { checks: Record<string, boolean> }) {
  return (
    <span className="flex flex-wrap gap-x-4 gap-y-1">
      {Object.entries(checks).map(([name, passed], i) => (
        <motion.span
          key={name}
          className={`inline-flex items-center gap-1.5 font-medium ${passed ? "text-leaf" : "text-chilli"}`}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.12 }}
        >
          <svg
            width="14"
            height="14"
            viewBox="0 0 14 14"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <motion.path
              d={passed ? "M2.5 7.5 L5.5 10.5 L11.5 3.5" : "M3 3 L11 11 M11 3 L3 11"}
              initial={{ pathLength: 0 }}
              animate={{ pathLength: 1 }}
              transition={{ duration: 0.35, delay: 0.15 + i * 0.12 }}
            />
          </svg>
          {CHECKS[name] ?? name}
          <span className="sr-only">{passed ? "passed" : "did not pass"}</span>
        </motion.span>
      ))}
    </span>
  );
}
