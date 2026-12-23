import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { type NewItem, type Place, type ReadItem, readItems } from "../lib/api";
import { said } from "../lib/load";
import { useStill, useTick } from "../lib/still";
import { rupees } from "../lib/words";
import { SmallBowl } from "./Food";

type Row = ReadItem & { id: number; amount: string };
type Props = { to: "pantry" | "list"; label: string; onAdd: (items: NewItem[]) => Promise<boolean> };

const HINTS = ["1 kg rice and 6 eggs", "500 ml milk, half kg paneer", "2 onions, a dozen bananas"];
const UNITS = ["g", "kg", "ml", "litre", "piece", "dozen"];
const PLACES: Record<Place, string> = { room: "Shelf", fridge: "Fridge", freezer: "Freezer" };

/** Type it as you would say it. What was understood is shown for you to correct before it is added. */
export function AddBox({ to, label, onAdd }: Props) {
  const [text, setText] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const hint = HINTS[useTick(3800, !useStill() && !text) % HINTS.length];

  async function read() {
    if (!text.trim() || busy) return;
    setBusy(true);
    setProblem("");
    try {
      const found = await readItems(text.trim(), to);
      if (!found.length) setProblem("We could not find any food in that. Try “1 kg rice and 6 eggs”.");
      else {
        setRows(found.map((item, id) => ({ ...item, id, amount: item.qty === null ? "" : String(item.qty) })));
        setText("");
      }
    } catch (error) {
      setProblem(said(error));
    } finally {
      setBusy(false);
    }
  }

  const change = (id: number, update: Partial<Row>) =>
    setRows((all) => all.map((row) => (row.id === id ? { ...row, ...update } : row)));
  const ready = rows.every((row) => Number(row.amount) > 0 && row.unit);

  async function add() {
    setBusy(true);
    const items = rows.map((row) => ({
      name: row.name,
      qty: Number(row.amount),
      unit: row.unit!,
      ...(to === "pantry" && { place: row.place }),
    }));
    if (await onAdd(items)) setRows([]);
    setBusy(false);
  }

  return (
    <div className="rounded-2xl border border-line bg-card p-2">
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          void read();
        }}
      >
        <input
          aria-label={label}
          placeholder={hint}
          value={text}
          maxLength={2000}
          onChange={(event) => setText(event.target.value)}
          className="h-11 min-w-0 flex-1 rounded-lg bg-transparent px-3 outline-none placeholder:text-ink-3 focus-visible:bg-raised"
        />
        <button
          type="submit"
          disabled={!text.trim() || busy}
          className="button-main disabled:bg-raised disabled:text-ink-3 disabled:opacity-100"
        >
          Add
        </button>
      </form>
      {problem && (
        <p role="alert" className="px-3 py-2 text-sm text-chilli">
          {problem}
        </p>
      )}
      <AnimatePresence initial={false}>
        {rows.length > 0 && (
          <motion.div
            className="overflow-hidden"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
          >
            <div className="px-3 pt-3 pb-2">
              <h2 className="font-semibold">Is this right?</h2>
              <ul>
                {rows.map((row, i) => (
                  <motion.li
                    key={row.id}
                    className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line py-3 first:border-t-0"
                    initial={{ opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: i * 0.07 }}
                  >
                    <SmallBowl food={row.ingredient ?? row.name} section={row.section} size={40} />
                    <div className="min-w-32 flex-1">
                      <p className="font-medium wrap-anywhere">{row.name}</p>
                      <p className={`text-xs ${row.unsure && !row.amount ? "text-chilli" : "text-ink-3"}`}>
                        {row.unsure && !row.amount
                          ? row.unsure
                          : !row.verified
                            ? "We do not know this food, so it is not verified for allergies"
                            : to === "list"
                              ? row.rupees !== null && `About ${rupees(row.rupees)}, an estimate`
                              : row.expires_on && `Should last until about ${shortDate(row.expires_on)}, an estimate`}
                      </p>
                    </div>
                    <div className="flex w-full items-center gap-2 sm:w-auto">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        inputMode="decimal"
                        aria-label={`Amount of ${row.name}`}
                        value={row.amount}
                        onChange={(event) =>
                          change(row.id, { amount: event.target.value, expires_on: row.expires_on, rupees: null })
                        }
                        className="field h-10 w-20 min-w-0 flex-1 tabular-nums sm:flex-none"
                      />
                      <select
                        aria-label={`Unit for ${row.name}`}
                        value={row.unit ?? ""}
                        onChange={(event) => change(row.id, { unit: event.target.value, rupees: null })}
                        className="field h-10 min-w-0 px-2"
                      >
                        <option value="" disabled>
                          Unit
                        </option>
                        {UNITS.map((unit) => (
                          <option key={unit}>{unit}</option>
                        ))}
                      </select>
                      {to === "pantry" && (
                        <select
                          aria-label={`Where ${row.name} is kept`}
                          value={row.place}
                          onChange={(event) => change(row.id, { place: event.target.value as Place, expires_on: null })}
                          className="field h-10 min-w-0 px-2"
                        >
                          {Object.entries(PLACES).map(([place, name]) => (
                            <option key={place} value={place}>
                              {name}
                            </option>
                          ))}
                        </select>
                      )}
                      <button
                        type="button"
                        aria-label={`Leave out ${row.name}`}
                        onClick={() => setRows((all) => all.filter((other) => other.id !== row.id))}
                        className="press grid size-10 shrink-0 place-items-center rounded-lg text-ink-3 hover:bg-raised hover:text-ink"
                      >
                        <Cross />
                      </button>
                    </div>
                  </motion.li>
                ))}
              </ul>
              <div className="mt-2 flex gap-2">
                <button type="button" onClick={add} disabled={!ready || busy} className="button-main">
                  {to === "pantry" ? "Add to the kitchen" : "Add to the list"}
                </button>
                <button type="button" onClick={() => setRows([])} className="button-plain h-11">
                  Cancel
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function Cross() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 14 14"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M3 3 L11 11 M11 3 L3 11" />
    </svg>
  );
}

export const shortDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
