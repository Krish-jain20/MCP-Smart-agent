import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { AddBox, Cross } from "../components/AddBox";
import { Link } from "../components/Link";
import { Count } from "../components/Moving";
import { Loading, Page, Problem } from "../components/Page";
import { useShell } from "../components/Shell";
import {
  addToShopping,
  type Done,
  getShopping,
  type ListEntry,
  putAway,
  removeFromShopping,
  type Shopping as ShoppingData,
  tickItem,
} from "../lib/api";
import { said, useLoad } from "../lib/load";
import { kitchenAmount, rupees } from "../lib/words";

export function Shopping() {
  const { data, problem, reload, setData } = useLoad(getShopping);
  const { tell, warn } = useShell();
  const [busy, setBusy] = useState(false);
  const items = data?.list.sections.flatMap((s) => s.items) ?? [];
  const ticked = items.filter((i) => i.ticked).length;

  async function act(work: Promise<Done>): Promise<boolean> {
    setBusy(true);
    try {
      tell(await work, reload);
      await reload();
      return true;
    } catch (error) {
      warn(said(error));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function tick(entry: ListEntry) {
    // Shown at once, and put right by the reload if it could not be saved.
    setData((now) => now && withTick(now, entry.id, !entry.ticked));
    try {
      await tickItem(entry.id, !entry.ticked);
    } catch (error) {
      warn(said(error));
    }
    await reload();
  }

  return (
    <Page wall="aubergine" title="What to buy" panel={data && <Budget data={data} />}>
      <AddBox to="list" label="Add to the shopping list" onAdd={(added) => act(addToShopping(added))} />
      {problem && !data ? (
        <div className="mt-8">
          <Problem message={problem} onRetry={reload} />
        </div>
      ) : !data ? (
        <div className="mt-8">
          <Loading />
        </div>
      ) : !items.length ? (
        <p className="mt-10 max-w-[48ch] text-ink-2">
          Your list is empty. Type what you need above, or{" "}
          <Link href="/recipes" className="font-medium text-wall underline underline-offset-4">
            pick a recipe
          </Link>{" "}
          and add what it is missing.
        </p>
      ) : (
        <>
          {data.list.sections.map(({ section, items: entries }) => (
            <section key={section} className="mt-8">
              <h2 className="font-semibold">{section[0]!.toUpperCase() + section.slice(1)}</h2>
              <ul className="mt-2">
                <AnimatePresence initial={false}>
                  {entries.map((entry) => (
                    <motion.li
                      key={entry.id}
                      layout="position"
                      className="flex items-center gap-2 border-t border-line first:border-t-0"
                      exit={{ opacity: 0, x: 60 }}
                    >
                      <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-4 rounded-lg py-3 hover:bg-card">
                        <input
                          type="checkbox"
                          checked={entry.ticked}
                          onChange={() => void tick(entry)}
                          className="size-5 shrink-0 accent-wall"
                        />
                        <span className="min-w-0 flex-1">
                          <span className={`relative font-medium wrap-anywhere ${entry.ticked ? "text-ink-3" : ""}`}>
                            {entry.name}
                            <motion.span
                              className="absolute inset-x-0 top-1/2 h-0.5 origin-left rounded-full bg-wall"
                              initial={false}
                              animate={{ scaleX: entry.ticked ? 1 : 0 }}
                              aria-hidden="true"
                            />
                          </span>
                          <span className="block text-sm tabular-nums text-ink-2">
                            {kitchenAmount(entry.qty, entry.unit)}
                            {!entry.verified && ", not verified for allergies"}
                          </span>
                        </span>
                        <span className="shrink-0 text-sm tabular-nums text-ink-2">
                          {entry.estimated_rupees === null ? "no price" : `about ${rupees(entry.estimated_rupees)}`}
                        </span>
                      </label>
                      <button
                        type="button"
                        aria-label={`Remove ${entry.name}`}
                        onClick={() => void act(removeFromShopping(entry.id))}
                        className="press grid size-10 shrink-0 place-items-center rounded-lg text-ink-3 hover:bg-card hover:text-ink"
                      >
                        <Cross />
                      </button>
                    </motion.li>
                  ))}
                </AnimatePresence>
              </ul>
            </section>
          ))}
          <AnimatePresence>
            {ticked > 0 && (
              <motion.div
                className="sticky bottom-20 mt-8 flex justify-center lg:bottom-6"
                initial={{ opacity: 0, y: 40 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 40 }}
              >
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void act(putAway())}
                  className="button-main h-12 shadow-[0_8px_24px_rgb(27_35_32/0.18)] disabled:opacity-100"
                >
                  Put {ticked} {ticked === 1 ? "thing" : "things"} in the kitchen
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </>
      )}
    </Page>
  );
}

function withTick(data: ShoppingData, id: number, ticked: boolean): ShoppingData {
  const sections = data.list.sections.map((s) => ({
    ...s,
    items: s.items.map((i) => (i.id === id ? { ...i, ticked } : i)),
  }));
  const left = sections.flatMap((s) => s.items).filter((i) => !i.ticked);
  const total = left.reduce((sum, i) => sum + (i.estimated_rupees ?? 0), 0);
  return { ...data, list: { ...data.list, sections, estimated_total_rupees: total } };
}

/** The list as a message, without anything already ticked. */
export function asMessage({ list }: ShoppingData): string {
  const lines = list.sections.flatMap(({ section, items }) => {
    const left = items.filter((i) => !i.ticked);
    return left.length
      ? [
          `*${section[0]!.toUpperCase()}${section.slice(1)}*`,
          ...left.map((i) => `- ${i.name}, ${kitchenAmount(i.qty, i.unit)}`),
          "",
        ]
      : [];
  });
  return ["Shopping list", "", ...lines, `About ${rupees(list.estimated_total_rupees)} (estimate)`].join("\n");
}

function Budget({ data }: { data: ShoppingData }) {
  const total = data.list.estimated_total_rupees;
  const budget = data.weekly_budget;
  const share = budget ? total / budget : 0;
  const without = data.list.without_a_price;
  const left = data.list.sections.some((s) => s.items.some((i) => !i.ticked));
  return (
    <>
      <div className="relative mx-auto my-8 aspect-square w-full max-w-72 lg:my-auto lg:max-w-80">
        <svg viewBox="-110 -110 220 220" className="size-full" aria-hidden="true">
          <circle r="98" fill="none" stroke="white" strokeOpacity="0.16" strokeWidth="14" />
          {total > 0 && budget && (
            <motion.circle
              r="98"
              fill="none"
              stroke={share > 1 ? "#ff8a72" : "#ffb41f"}
              strokeWidth="14"
              strokeLinecap="round"
              transform="rotate(-90)"
              initial={{ pathLength: 0 }}
              animate={{ pathLength: Math.min(share, 1) }}
              transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
            />
          )}
        </svg>
        <div className="absolute inset-0 grid place-content-center text-center">
          <p className="title text-5xl tabular-nums">
            <Count to={Math.round(total)} format={rupees} />
          </p>
          <p className="mt-1 text-sm text-white/85">
            {budget ? `of your ${rupees(budget)} for the week` : "for what is left to buy"}
          </p>
        </div>
      </div>
      <div className="text-sm text-white/85">
        {share > 1 && (
          <p className="font-semibold text-white">This is {rupees(total - budget!)} more than your weekly budget.</p>
        )}
        <p>
          Prices are estimates.{without.length > 0 && ` No price for ${without.join(", ")}, so the total is too low.`}
        </p>
        {left && (
          <a
            href={`https://wa.me/?text=${encodeURIComponent(asMessage(data))}`}
            target="_blank"
            rel="noreferrer"
            className="press mt-4 inline-flex h-11 items-center rounded-lg border border-white/40 px-5 font-semibold text-white outline-white hover:bg-white/10"
          >
            Share on WhatsApp
          </a>
        )}
      </div>
    </>
  );
}
