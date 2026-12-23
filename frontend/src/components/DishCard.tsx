import { AnimatePresence, motion } from "motion/react";
import { useId, useState } from "react";

import { type Dish, getRecipe, type Recipe } from "../lib/api";
import { amount, ingredientName, minutes } from "../lib/words";
import { SmallBowl } from "./Food";
import { Count } from "./Moving";

type Props = {
  dish: Dish;
  /** Its place in the list, so that the cards arrive one after another. */
  index: number;
  /** Only what is special to this dish. What is true of all of them is said once, below. */
  notes: string[];
  selected: boolean;
  onSelect: () => void;
  onChoose: (() => void) | null;
};

/** One suggested dish. The selected one is on the thali. */
export function DishCard({ dish, index, notes, selected, onSelect, onChoose }: Props) {
  const { facts } = dish;
  const [open, setOpen] = useState(false);
  const [recipe, setRecipe] = useState<Recipe | null>(null);
  const [problem, setProblem] = useState("");
  const panel = useId();

  async function toggle() {
    setOpen(!open);
    if (open || recipe) return;
    setProblem("");
    try {
      setRecipe(await getRecipe(facts.id));
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "The recipe could not be opened.");
    }
  }

  return (
    <motion.li
      className="relative rounded-2xl border border-line bg-card p-5"
      initial={{ opacity: 0, y: 36 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 210, damping: 24, delay: 0.15 + index * 0.13 }}
    >
      {/* One outline that slides from card to card, in the colour of the wall. */}
      {selected && (
        <motion.span
          layoutId="on-the-thali"
          className="pointer-events-none absolute -inset-px rounded-2xl border-2 border-wall"
        />
      )}
      <div className="flex items-baseline justify-between gap-4">
        <h3 className="title text-[1.375rem] leading-7">{facts.title}</h3>
        <span className="shrink-0 font-semibold tabular-nums text-wall">
          <Count to={facts.minutes.total} format={minutes} />
        </span>
      </div>
      <p className="mt-1 text-xs text-ink-3">
        {facts.cuisine}. {facts.label}
        {facts.minutes.wait > 0 && `. Includes ${minutes(facts.minutes.wait)} of waiting`}
      </p>
      <TimeBar minutes={facts.minutes} />
      <p className="mt-4">{dish.why}</p>
      <Bowls dish={dish} />
      <p className="mt-2 text-sm text-ink-2">
        {facts.missing.length ? `To buy: ${facts.missing.join(", ")}` : "You have everything for this"}
      </p>
      {notes.map((note) => (
        <p key={note} className="mt-1 text-xs text-ink-3">
          {note}
        </p>
      ))}

      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls={panel}
          className="press h-10 rounded-lg border border-line bg-raised px-4 text-sm font-medium hover:bg-ground"
        >
          {open ? "Hide recipe" : "Show recipe"}
        </button>
        {!selected && (
          <button
            type="button"
            onClick={onSelect}
            className="press h-10 rounded-lg px-3 text-sm font-medium hover:bg-raised"
          >
            See on the thali
          </button>
        )}
        {onChoose && (
          <button
            type="button"
            onClick={onChoose}
            className="press h-10 rounded-lg px-3 text-sm font-medium hover:bg-raised"
          >
            Choose this one
          </button>
        )}
      </div>

      <div id={panel}>
        <AnimatePresence initial={false}>
          {open && (
            <motion.div
              className="overflow-hidden"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
            >
              {!recipe && !problem && <p className="pt-4 text-sm text-ink-2">Opening the recipe…</p>}
              {problem && <p className="pt-4 text-sm text-chilli">{problem}</p>}
              {recipe && <FullRecipe recipe={recipe} />}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.li>
  );
}

const PARTS = [
  { name: "prep", color: "bg-turmeric" },
  { name: "cook", color: "bg-chilli" },
  { name: "wait", color: "bg-[#8aa7a3]" },
] as const;

/** How the time divides between preparing, cooking and waiting. */
export function TimeBar({ minutes: time }: { minutes: Dish["facts"]["minutes"] }) {
  const parts = PARTS.filter((p) => time[p.name] > 0);
  return (
    <div className="mt-3">
      <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
        {parts.map((p, i) => (
          <motion.span
            key={p.name}
            className={`h-full min-w-1.5 origin-left ${p.color}`}
            style={{ flex: time[p.name] }}
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 1 }}
            transition={{ duration: 0.6, delay: 0.4 + i * 0.25, ease: [0.22, 1, 0.36, 1] }}
          />
        ))}
      </div>
      <p className="mt-2 flex gap-4 text-xs text-ink-2">
        {parts.map((p) => (
          <span key={p.name} className="inline-flex items-center gap-1.5">
            <span className={`size-2 rounded-full ${p.color}`} aria-hidden="true" />
            {minutes(time[p.name])} {p.name}
          </span>
        ))}
      </p>
    </div>
  );
}

/** The dish's ingredients at a glance. The line below names what is missing. */
function Bowls({ dish }: { dish: Dish }) {
  return (
    <ul className="mt-4 flex flex-wrap gap-1.5" aria-hidden="true">
      {dish.bowls.slice(0, 8).map((b, i) => (
        <motion.li
          key={b.key}
          title={b.name}
          initial={{ scale: 0 }}
          animate={{ scale: 1 }}
          whileHover={{ y: -4 }}
          transition={{ type: "spring", stiffness: 340, damping: 18, delay: 0.35 + i * 0.05 }}
        >
          <SmallBowl food={b.key} section={b.section} have={b.share_at_home} size={32} />
        </motion.li>
      ))}
    </ul>
  );
}

export function FullRecipe({ recipe }: { recipe: Recipe }) {
  return (
    <div className="mt-5 border-t border-line pt-5">
      <h4 className="font-semibold">Ingredients for {recipe.servings}</h4>
      <ul className="mt-2 grid gap-x-8 sm:grid-cols-2">
        {recipe.ingredients.map((line, i) => (
          <li key={i} className="flex justify-between gap-4 border-b border-line py-2 text-sm">
            <span>
              {ingredientName(line.text)}
              {line.optional && <span className="text-ink-3"> (optional)</span>}
            </span>
            <span className="shrink-0 tabular-nums text-ink-2">{amount(line.qty, line.unit)}</span>
          </li>
        ))}
      </ul>
      <h4 className="mt-6 font-semibold">Steps</h4>
      <ol className="mt-2 list-decimal space-y-2 pl-5 marker:text-ink-3">
        {recipe.steps.map((step, i) => (
          <li key={i} className="pl-1">
            {step.text}
          </li>
        ))}
      </ol>
      {recipe.tips.length > 0 && <p className="mt-5 text-sm text-ink-2">{recipe.tips.join(" ")}</p>}
      <p className="mt-2 text-sm text-ink-2">{recipe.storage}</p>
    </div>
  );
}
