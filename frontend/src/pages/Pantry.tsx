import { AnimatePresence, motion } from "motion/react";
import { useRef, useState } from "react";

import { AddBox } from "../components/AddBox";
import { SmallBowl } from "../components/Food";
import { Count } from "../components/Moving";
import { Loading, Page, Problem } from "../components/Page";
import { useShell } from "../components/Shell";
import { addToPantry, type Done, finishItem, getPantry, type Item, type Place } from "../lib/api";
import { said, useLoad } from "../lib/load";
import { kitchenAmount, useBy } from "../lib/words";

const PLACES: [Place | "all", string][] = [
  ["all", "Everything"],
  ["fridge", "Fridge"],
  ["room", "Shelf"],
  ["freezer", "Freezer"],
];

export function Pantry() {
  const { data: items, problem, reload } = useLoad(getPantry);
  const { tell, warn } = useShell();
  const [place, setPlace] = useState<Place | "all">("all");
  const [open, setOpen] = useState<number | null>(null);
  const list = useRef<HTMLDivElement>(null);

  async function act(work: Promise<Done>): Promise<boolean> {
    try {
      tell(await work, reload);
      setOpen(null);
      await reload();
      return true;
    } catch (error) {
      warn(said(error));
      return false;
    }
  }

  const shown = (items ?? []).filter((item) => place === "all" || item.place === place);
  const groups = grouped(shown);
  const soon = (items ?? []).filter((i) => i.days_left !== null && i.days_left >= 0 && i.days_left < 7);

  function find(id: number) {
    setPlace("all");
    setOpen(id);
    requestAnimationFrame(() =>
      list.current?.querySelector(`[data-item="${id}"]`)?.scrollIntoView({ block: "center" }),
    );
  }

  return (
    <Page
      wall="peacock"
      title="What's at home"
      panel={
        items && (
          <>
            <p className="mt-4 max-w-[40ch] text-white/85">
              <strong className="font-semibold tabular-nums text-white">
                <Count to={soon.length} /> of <Count to={items.length} /> things
              </strong>{" "}
              should be used this week. Pick one to find it in the list.
            </p>
            <Week items={soon} onPick={find} />
          </>
        )
      }
    >
      <AddBox to="pantry" label="Add food" onAdd={(added) => act(addToPantry(added))} />
      {problem && !items ? (
        <div className="mt-8">
          <Problem message={problem} onRetry={reload} />
        </div>
      ) : !items ? (
        <div className="mt-8">
          <Loading />
        </div>
      ) : (
        <div ref={list} className="mt-6">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Where it is kept">
            {PLACES.map(([key, name]) => (
              <button
                key={key}
                type="button"
                aria-pressed={place === key}
                onClick={() => setPlace(key)}
                className="chip"
              >
                {name}
                <span className="tabular-nums opacity-75">
                  {key === "all" ? items.length : items.filter((i) => i.place === key).length}
                </span>
              </button>
            ))}
          </div>
          {!shown.length && (
            <p className="mt-10 text-ink-2">
              {items.length ? "Nothing is kept here." : "Your kitchen is empty. Type what you have in the box above."}
            </p>
          )}
          {groups.map(([name, group]) => (
            <section key={name} className="mt-8">
              <h2 className={`font-semibold ${name === PAST ? "text-chilli" : ""}`}>{name}</h2>
              {name === PAST && (
                <p className="text-sm text-ink-2">The dates are estimates, but do not cook with these.</p>
              )}
              <ul className="mt-2">
                <AnimatePresence initial={false}>
                  {group.map((item) => (
                    <Row
                      key={item.id}
                      item={item}
                      open={open === item.id}
                      onToggle={() => setOpen(open === item.id ? null : item.id)}
                      onFinish={(how, qty) => act(finishItem(item.id, how, qty))}
                    />
                  ))}
                </AnimatePresence>
              </ul>
            </section>
          ))}
        </div>
      )}
    </Page>
  );
}

const PAST = "Past the estimated date";

/** What needs attention comes first, and the rest is by section. */
export function grouped(items: Item[]): [string, Item[]][] {
  const groups = new Map<string, Item[]>();
  const put = (name: string, item: Item) => groups.set(name, [...(groups.get(name) ?? []), item]);
  for (const item of items.filter((i) => i.status === "past its date")) put(PAST, item);
  for (const item of items.filter((i) => i.status === "use soon")) put("Use soon", item);
  const rest = items.filter((i) => i.status === "fresh" || i.status === "no date");
  for (const item of rest.toSorted((a, b) => (a.section ?? "z").localeCompare(b.section ?? "z"))) {
    const section = item.section ?? "not verified";
    put(section[0]!.toUpperCase() + section.slice(1), item);
  }
  return [...groups];
}

type RowProps = {
  item: Item;
  open: boolean;
  onToggle: () => void;
  onFinish: (how: "used" | "wasted", qty: number) => Promise<boolean>;
};

function Row({ item, open, onToggle, onFinish }: RowProps) {
  const [amount, setAmount] = useState(String(item.qty));
  const [busy, setBusy] = useState(false);
  const qty = Number(amount);
  const fine = qty > 0 && qty <= item.qty;

  async function finish(how: "used" | "wasted") {
    setBusy(true);
    await onFinish(how, qty);
    setBusy(false);
  }

  return (
    <motion.li
      layout="position"
      data-item={item.id}
      className="border-t border-line first:border-t-0"
      exit={{ opacity: 0, x: 60 }}
    >
      <button
        type="button"
        onClick={() => {
          setAmount(String(item.qty));
          onToggle();
        }}
        aria-expanded={open}
        className="flex w-full items-center gap-4 rounded-lg py-3 text-left hover:bg-card"
      >
        <SmallBowl food={item.ingredient ?? item.name} section={item.section} days={item.days_left} size={48} />
        <span className="min-w-0 flex-1">
          <span className="block font-medium wrap-anywhere">{item.name}</span>
          <span className="block text-sm tabular-nums text-ink-2">
            {kitchenAmount(item.qty, item.unit)}
            {item.low_stock && <span className="font-medium text-chilli">, running low</span>}
          </span>
        </span>
        <span className={`shrink-0 text-right text-sm tabular-nums ${tone(item)}`}>
          {item.days_left === null ? "no date" : item.days_left > 60 ? "keeps for months" : useBy(item.days_left)}
        </span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            className="overflow-hidden"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
          >
            <div className="flex flex-wrap items-center gap-2 pb-4 pl-16">
              <label className="flex items-center gap-2 text-sm text-ink-2">
                Amount
                <input
                  type="number"
                  min="0"
                  max={item.qty}
                  step="any"
                  inputMode="decimal"
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                  className="field h-10 w-24 tabular-nums"
                />
                {item.unit}
              </label>
              <button type="button" disabled={!fine || busy} onClick={() => finish("used")} className="button-quiet">
                Used it
              </button>
              <button
                type="button"
                disabled={!fine || busy}
                onClick={() => finish("wasted")}
                className="button-plain disabled:opacity-50"
              >
                Threw it away
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.li>
  );
}

const tone = ({ days_left }: Item) =>
  days_left === null || days_left > 3
    ? "text-ink-3"
    : days_left <= 1
      ? "font-medium text-chilli"
      : "font-medium text-ink";

/** The next seven days as shelves. Each bowl stands on the last day it should be used. */
function Week({ items, onPick }: { items: Item[]; onPick: (id: number) => void }) {
  const today = new Date();
  const days = Array.from({ length: 7 }, (_, i) => {
    const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() + i);
    return {
      name: i === 0 ? "Today" : day.toLocaleDateString("en-IN", { weekday: "short" }),
      items: items.filter((item) => item.days_left === i),
    };
  });
  const most = 4;
  return (
    <div className="mt-8 lg:my-auto">
      <ol className="grid grid-cols-7 gap-1">
        {days.map((day, d) => (
          <li key={d} className="flex flex-col">
            <div className="flex min-h-24 flex-1 flex-col-reverse items-center gap-1 pb-1.5">
              {day.items.slice(0, most).map((item, i) => (
                <motion.button
                  key={item.id}
                  type="button"
                  onClick={() => onPick(item.id)}
                  aria-label={`${item.name}, ${useBy(item.days_left)}`}
                  title={item.name}
                  className="w-full max-w-14 rounded-full outline-white"
                  initial={{ y: -160, opacity: 0 }}
                  animate={{ y: 0, opacity: 1 }}
                  whileHover={{ scale: 1.12 }}
                  transition={{ type: "spring", stiffness: 260, damping: 20, delay: 0.2 + d * 0.06 + i * 0.09 }}
                >
                  <SmallBowl food={item.ingredient ?? item.name} section={item.section} fluid />
                </motion.button>
              ))}
              {day.items.length > most && (
                <span className="text-xs tabular-nums text-white/85">and {day.items.length - most} more</span>
              )}
            </div>
            <div className="border-t-2 border-white/60 pt-1.5 text-center text-xs text-white/85">{day.name}</div>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-xs text-white/75">Dates are estimates. They do not promise that food is safe to eat.</p>
    </div>
  );
}
