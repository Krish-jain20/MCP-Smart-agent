import { motion } from "motion/react";
import { useDeferredValue, useState } from "react";

import { SmallThali } from "../components/Food";
import { Link } from "../components/Link";
import { Count } from "../components/Moving";
import { Loading, Page, Problem } from "../components/Page";
import { type Filters, getRecipes, type RecipeList } from "../lib/api";
import { useLoad } from "../lib/load";
import { wallFor } from "../lib/look";
import { minutes } from "../lib/words";

const NONE: Filters = { query: "", cuisine: "", meal: "", max_minutes: "" };
const TIMES = ["15", "30", "45", "60"];
const PAGE = 12;

export function Recipes() {
  const [filters, setFilters] = useState(NONE);
  const [count, setCount] = useState(PAGE);
  // Typing stays quick, and the list follows.
  const wanted = useDeferredValue(filters);
  const { data, problem, reload } = useLoad(() => getRecipes(wanted), JSON.stringify(wanted));

  const change = (update: Partial<Filters>) => {
    setFilters((now) => ({ ...now, ...update }));
    setCount(PAGE);
  };
  const filtered = Object.values(filters).some(Boolean);

  return (
    <Page
      wall="leaf"
      title="Find a recipe"
      panel={
        <div className="mt-6 space-y-6">
          <input
            type="search"
            aria-label="Search recipes"
            placeholder="A dish, or an ingredient like paneer"
            value={filters.query}
            maxLength={200}
            onChange={(event) => change({ query: event.target.value })}
            className="h-12 w-full rounded-lg bg-card px-4 text-ink outline-none placeholder:text-ink-3 focus-visible:ring-4 focus-visible:ring-turmeric"
          />
          <Choice
            label="Ready in"
            options={TIMES.map((t) => [t, `${t} min`])}
            value={filters.max_minutes}
            onChange={(max_minutes) => change({ max_minutes })}
          />
          <Choice
            label="Meal"
            options={(data?.meals ?? []).map((m) => [m, m[0]!.toUpperCase() + m.slice(1)])}
            value={filters.meal}
            onChange={(meal) => change({ meal })}
          />
          <Choice
            label="Cuisine"
            options={(data?.cuisines ?? []).map((c) => [c, c])}
            value={filters.cuisine}
            onChange={(cuisine) => change({ cuisine })}
          />
          {filtered && (
            <button
              type="button"
              onClick={() => change(NONE)}
              className="press h-10 rounded-lg px-3 -ml-3 text-sm font-semibold text-turmeric outline-white hover:bg-white/10"
            >
              Clear all
            </button>
          )}
        </div>
      }
    >
      {problem ? (
        <Problem message={problem} onRetry={reload} />
      ) : !data ? (
        <Loading />
      ) : (
        <Results data={data} count={count} onMore={() => setCount((n) => n + PAGE)} />
      )}
    </Page>
  );
}

type ChoiceProps = { label: string; options: [string, string][]; value: string; onChange: (value: string) => void };

function Choice({ label, options, value, onChange }: ChoiceProps) {
  return (
    <div role="group" aria-label={label}>
      <p className="text-sm font-medium text-white/85">{label}</p>
      <div className="-mx-4 mt-2 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0">
        {options.map(([key, name]) => (
          <button
            key={key}
            type="button"
            aria-pressed={value === key}
            onClick={() => onChange(value === key ? "" : key)}
            className="press h-10 shrink-0 rounded-lg border border-white/30 px-3 text-sm font-medium outline-white hover:border-white aria-pressed:border-turmeric aria-pressed:bg-turmeric aria-pressed:text-ink"
          >
            {name}
          </button>
        ))}
      </div>
    </div>
  );
}

function Results({ data, count, onMore }: { data: RecipeList; count: number; onMore: () => void }) {
  const { recipes, not_suitable: blocked, checked_for: people } = data;
  return (
    <>
      <p className="text-ink-2" aria-live="polite">
        <strong className="font-semibold tabular-nums text-ink">
          <Count to={recipes.length} /> {recipes.length === 1 ? "recipe suits" : "recipes suit"}
        </strong>{" "}
        {new Intl.ListFormat("en").format(people)} today. What uses up your food comes first.
      </p>
      {!recipes.length && (
        <p className="mt-6 max-w-[48ch]">
          {blocked.length
            ? "Some recipes match, but none suits everyone eating. The reasons are below."
            : "No saved recipe matches. Try another word, or clear a filter."}
        </p>
      )}
      <ul className="mt-6 grid gap-4 sm:grid-cols-2">
        {recipes.slice(0, count).map((recipe, i) => (
          <motion.li
            key={recipe.id}
            layout="position"
            initial={{ opacity: 0, y: 28 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ type: "spring", stiffness: 210, damping: 24, delay: (i % PAGE) * 0.04 }}
          >
            <Link
              href={`/recipes/${recipe.id}`}
              className="group flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-card hover:border-ink-3"
            >
              <span data-wall={wallFor(recipe.bowls)} className="block h-40 overflow-hidden bg-[var(--wall)]">
                <SmallThali
                  bowls={recipe.bowls}
                  className="mx-auto mt-4 w-56 transition-transform duration-700 ease-out group-hover:rotate-[60deg]"
                />
              </span>
              <span className="flex flex-1 flex-col p-4">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="title text-xl leading-6">{recipe.title}</span>
                  <span className="shrink-0 text-sm tabular-nums text-ink-2">{minutes(recipe.minutes.total)}</span>
                </span>
                <span className="mt-1 text-xs text-ink-3">
                  {recipe.cuisine}. {recipe.label}
                </span>
                <span className="mt-3 text-sm text-ink-2">
                  {recipe.uses_soon.length > 0 && (
                    <span className="block font-medium text-leaf">
                      Uses up {recipe.uses_soon.join(", ").toLowerCase()}
                    </span>
                  )}
                  {recipe.missing.length ? `${recipe.missing.length} to buy` : "You have everything"}
                </span>
              </span>
            </Link>
          </motion.li>
        ))}
      </ul>
      {recipes.length > count && (
        <button type="button" onClick={onMore} className="button-quiet mt-6">
          Show {Math.min(PAGE, recipes.length - count)} more
        </button>
      )}
      {blocked.length > 0 && (
        <details className="group mt-10 border-t border-line pt-6">
          <summary className="cursor-pointer rounded-lg font-semibold">
            {blocked.length} {blocked.length === 1 ? "recipe does" : "recipes do"} not suit everyone today
          </summary>
          <ul className="mt-4">
            {blocked.map((recipe) => (
              <li key={recipe.id} className="border-t border-line py-3 first:border-t-0">
                <p className="font-medium">{recipe.title}</p>
                <ul className="text-sm text-ink-2">
                  {recipe.problems.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
