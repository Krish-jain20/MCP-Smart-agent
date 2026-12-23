import { useId, useState } from "react";

import { type Dish, getRecipe, type Recipe } from "../lib/api";
import { amount, ingredientName, minutes } from "../lib/words";

type Props = {
  dish: Dish;
  /** Only what is special to this dish. What is true of all of them is said once, below. */
  notes: string[];
  selected: boolean;
  onSelect: () => void;
  onChoose: (() => void) | null;
};

/** One suggested dish. The selected one is on the thali. */
export function DishCard({ dish, notes, selected, onSelect, onChoose }: Props) {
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
    <li className={`rounded-xl border bg-card p-5 ${selected ? "border-ink" : "border-line"}`}>
      <div className="flex items-baseline justify-between gap-4">
        <h3 className="title text-[1.375rem] leading-7">{facts.title}</h3>
        <span className="shrink-0 text-sm tabular-nums">{minutes(facts.minutes.total)}</span>
      </div>
      <p className="mt-1 text-xs text-ink-3">
        {facts.cuisine}. {facts.label}
        {facts.minutes.wait > 0 && `. Includes ${minutes(facts.minutes.wait)} of waiting`}
      </p>
      <p className="mt-3">{dish.why}</p>
      <p className="mt-3 text-sm text-ink-2">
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
          <button type="button" onClick={onSelect} className="press h-10 rounded-lg px-3 text-sm font-medium hover:bg-raised">
            See on the thali
          </button>
        )}
        {onChoose && (
          <button type="button" onClick={onChoose} className="press h-10 rounded-lg px-3 text-sm font-medium hover:bg-raised">
            Choose this one
          </button>
        )}
      </div>

      <div id={panel} hidden={!open}>
        {open && !recipe && !problem && <p className="mt-4 text-sm text-ink-2">Opening the recipe…</p>}
        {problem && <p className="mt-4 text-sm text-chilli">{problem}</p>}
        {recipe && <FullRecipe recipe={recipe} />}
      </div>
    </li>
  );
}

function FullRecipe({ recipe }: { recipe: Recipe }) {
  return (
    <div className="mt-5 border-t border-line pt-5">
      <h4 className="font-semibold">For {recipe.servings}</h4>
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
