import { motion } from "motion/react";
import { useState } from "react";

import { FullRecipe, TimeBar } from "../components/DishCard";
import { Link } from "../components/Link";
import { Rising } from "../components/Moving";
import { Loading, Problem } from "../components/Page";
import { useShell, useWall } from "../components/Shell";
import { Stage } from "../components/Stage";
import { buyMissing, getRecipePage, rate } from "../lib/api";
import { said, useLoad } from "../lib/load";
import { wallFor } from "../lib/look";
import { minutes } from "../lib/words";

const SPICE = ["Not spicy", "Mild", "Medium spicy", "Hot"];

export function Recipe({ id, onCook }: { id: number; onCook: (request: string) => void }) {
  const [servings, setServings] = useState<number | undefined>();
  const { data, problem, reload } = useLoad(() => getRecipePage(id, servings), `${id} ${servings}`);
  const { tell, warn } = useShell();
  const bowls = data?.bowls ?? [];
  useWall(data ? wallFor(bowls) : null);
  const facts = data?.recipe.summary;

  async function buy() {
    try {
      tell(await buyMissing(id), reload);
      await reload();
    } catch (error) {
      warn(said(error));
    }
  }

  async function give(person: string, stars: number) {
    try {
      tell(await rate(id, person, stars), reload);
      await reload();
    } catch (error) {
      warn(said(error));
    }
  }

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <Stage
        bowls={bowls}
        title={facts?.title ?? ""}
        below={facts && minutes(facts.minutes.total)}
        dish={facts?.title ?? " "}
      />
      <section className="mx-auto w-full max-w-[46rem] px-4 pt-6 pb-28 sm:px-8 lg:px-12 lg:pt-10" aria-label="Recipe">
        <Link href="/recipes" className="button-plain -ml-3">
          All recipes
        </Link>
        {problem && !data ? (
          <div className="mt-6">
            <Problem message={problem} onRetry={reload} />
          </div>
        ) : !data || !facts ? (
          <div className="mt-6">
            <Loading />
          </div>
        ) : (
          <>
            <h1 className="title mt-4 text-4xl leading-tight text-wall sm:text-5xl">
              <Rising text={facts.title} />
            </h1>
            <p className="mt-2 text-sm text-ink-2">
              {facts.cuisine}. {SPICE[facts.spice]}. {facts.label}
            </p>
            {!facts.suitable && (
              <div className="mt-5 rounded-2xl border-2 border-chilli bg-card p-5">
                <p className="font-semibold text-chilli">This does not suit everyone eating today</p>
                <ul className="mt-1 text-sm">
                  {facts.problems.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="mt-5">
              <TimeBar minutes={facts.minutes} />
            </div>
            <p className="mt-5">
              {facts.missing.length ? `To buy: ${facts.missing.join(", ")}` : "You have everything for this."}
            </p>
            {facts.notes.map((note) => (
              <p key={note} className="mt-1 text-sm text-ink-2">
                {note}
              </p>
            ))}
            {facts.suitable && (
              <div className="mt-5 flex flex-wrap gap-2">
                <button type="button" onClick={() => onCook(`Let's make ${facts.title}`)} className="button-main">
                  Plan this for today
                </button>
                {facts.missing.length > 0 && (
                  <button type="button" onClick={() => void buy()} className="button-quiet h-11">
                    Add what's missing to the list
                  </button>
                )}
              </div>
            )}

            <div className="mt-8 flex items-center gap-3 border-t border-line pt-6">
              <span className="text-sm text-ink-2">Amounts for</span>
              <Stepper value={data.recipe.servings} onChange={setServings} />
            </div>
            <FullRecipe recipe={data.recipe} />

            <h2 className="mt-8 border-t border-line pt-6 font-semibold">How did everyone like it?</h2>
            <ul className="mt-2">
              {data.stars.map(({ person, stars }) => (
                <li
                  key={person}
                  className="flex items-center justify-between border-t border-line py-1 first:border-t-0"
                >
                  <span>{person}</span>
                  <Stars person={person} stars={stars ?? 0} onGive={(n) => void give(person, n)} />
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}

function Stepper({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  const button =
    "press grid size-10 place-items-center rounded-lg border border-line bg-card text-xl hover:border-ink-3 disabled:opacity-40";
  return (
    <div className="flex items-center gap-2" role="group" aria-label="People">
      <button
        type="button"
        aria-label="Fewer people"
        disabled={value <= 1}
        onClick={() => onChange(value - 1)}
        className={button}
      >
        −
      </button>
      <span className="min-w-20 text-center font-semibold tabular-nums" aria-live="polite">
        {value} {value === 1 ? "person" : "people"}
      </span>
      <button
        type="button"
        aria-label="More people"
        disabled={value >= 100}
        onClick={() => onChange(value + 1)}
        className={button}
      >
        +
      </button>
    </div>
  );
}

function Stars({ person, stars, onGive }: { person: string; stars: number; onGive: (stars: number) => void }) {
  const [over, setOver] = useState(0);
  const lit = over || stars;
  return (
    <div className="flex" role="group" aria-label={`Stars from ${person}`} onPointerLeave={() => setOver(0)}>
      {[1, 2, 3, 4, 5].map((n) => (
        <motion.button
          key={n}
          type="button"
          aria-label={`${n} of 5`}
          aria-pressed={stars === n}
          onPointerEnter={(event) => event.pointerType === "mouse" && setOver(n)}
          onClick={() => onGive(n)}
          whileTap={{ scale: 1.35 }}
          className="grid size-10 place-items-center rounded-lg"
        >
          <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
            <path
              d="M11 2 L13.8 8 L20.4 8.8 L15.5 13.3 L16.8 19.8 L11 16.6 L5.2 19.8 L6.5 13.3 L1.6 8.8 L8.2 8 Z"
              className={`transition-colors ${n <= lit ? "fill-turmeric stroke-turmeric-deep" : "fill-none stroke-ink-3"}`}
              strokeWidth="1.4"
              strokeLinejoin="round"
            />
          </svg>
        </motion.button>
      ))}
    </div>
  );
}
