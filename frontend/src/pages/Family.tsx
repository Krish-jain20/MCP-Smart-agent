import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { Count } from "../components/Moving";
import { Loading, Page, Problem } from "../components/Page";
import { VegMark } from "../components/People";
import { useShell } from "../components/Shell";
import {
  addPerson,
  changePerson,
  type Family as FamilyData,
  getFamily,
  type Member,
  removePerson,
  setBudget,
} from "../lib/api";
import { said, useLoad } from "../lib/load";
import { rupees } from "../lib/words";

const DIETS: Record<string, string> = {
  any: "Eats everything",
  veg: "No meat, fish or egg",
  eggless: "No meat, fish or egg",
  vegan: "No meat, fish, egg, dairy or honey",
  jain: "No meat, fish, egg, honey, mushroom or root vegetables",
};
const title = (text: string) => text[0]!.toUpperCase() + text.slice(1);

export function Family() {
  const { data, problem, reload, setData } = useLoad(getFamily);
  const { tell, warn } = useShell();
  const [editing, setEditing] = useState<number | "new" | null>(null);

  async function act(work: Promise<FamilyData>, message: string): Promise<boolean> {
    try {
      setData(await work);
      setEditing(null);
      if (message) tell({ message, batch: null });
      return true;
    } catch (error) {
      warn(said(error));
      return false;
    }
  }

  return (
    <Page wall="aubergine" title="Who you cook for" panel={data && <Suits data={data} />}>
      {problem && !data ? (
        <Problem message={problem} onRetry={reload} />
      ) : !data ? (
        <Loading rows={4} />
      ) : (
        <>
          <p className="max-w-[56ch] text-ink-2">
            Every recipe is checked against the diets and allergies of whoever is eating today. If nobody is switched
            on, it is checked for everyone.
          </p>
          <ul className="mt-6 space-y-3">
            <AnimatePresence initial={false}>
              {data.people.map((person) => (
                <motion.li
                  key={person.id}
                  layout="position"
                  className="rounded-2xl border border-line bg-card p-5"
                  exit={{ opacity: 0, x: 60 }}
                >
                  {editing === person.id ? (
                    <Form
                      start={person}
                      family={data}
                      onSave={(member) => act(changePerson(person.id, member), `Saved ${member.name}.`)}
                      onCancel={() => setEditing(null)}
                      onRemove={
                        data.people.length > 1
                          ? () => act(removePerson(person.id), `Removed ${person.name}.`)
                          : undefined
                      }
                    />
                  ) : (
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
                      <div className={`min-w-40 flex-1 transition-opacity ${person.eating_today ? "" : "opacity-60"}`}>
                        <p className="flex items-center gap-2">
                          <span className="title text-xl">{person.name}</span>
                          <VegMark diet={person.diet} />
                        </p>
                        <p className="text-sm text-ink-2">{person.diet === "any" ? DIETS.any : title(person.diet)}</p>
                        <p className={`text-sm ${person.allergies.length ? "font-medium text-chilli" : "text-ink-2"}`}>
                          {person.allergies.length ? `Allergic to ${person.allergies.join(", ")}` : "No allergies"}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setEditing(person.id)}
                        aria-label={`Change ${person.name}`}
                        className="button-plain"
                      >
                        Change
                      </button>
                      <Switch
                        on={person.eating_today}
                        label={`${person.name} is eating today`}
                        onChange={(eating_today) =>
                          void act(changePerson(person.id, { ...bare(person), eating_today }), "")
                        }
                      />
                    </div>
                  )}
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
          {editing === "new" ? (
            <div className="mt-3 rounded-2xl border border-line bg-card p-5">
              <Form
                start={{ name: "", diet: "veg", allergies: [], eating_today: true }}
                family={data}
                onSave={(member) => act(addPerson(member), `Added ${member.name}.`)}
                onCancel={() => setEditing(null)}
              />
            </div>
          ) : (
            <button type="button" onClick={() => setEditing("new")} className="button-quiet mt-4">
              Add someone
            </button>
          )}
          <BudgetForm
            key={data.weekly_budget}
            budget={data.weekly_budget}
            onSave={(budget) =>
              act(setBudget(budget), budget ? `Your weekly budget is ${rupees(budget)}.` : "Your weekly budget is off.")
            }
          />
        </>
      )}
    </Page>
  );
}

const bare = ({ name, diet, allergies, eating_today }: Member): Member => ({ name, diet, allergies, eating_today });

function Switch({ on, label, onChange }: { on: boolean; label: string; onChange: (on: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={() => onChange(!on)}
      className="press flex h-10 items-center gap-3 rounded-lg px-1 text-sm font-medium"
    >
      <span className="whitespace-nowrap text-ink-2 sm:w-24 sm:text-right">{on ? "Eating today" : "Not today"}</span>
      <span
        className={`flex h-7 w-12 items-center rounded-full p-0.5 transition-colors ${on ? "justify-end bg-leaf" : "justify-start bg-ink-3/60"}`}
      >
        <motion.span
          layout
          className="size-6 rounded-full bg-white shadow"
          transition={{ type: "spring", stiffness: 500, damping: 32 }}
        />
      </span>
    </button>
  );
}

type FormProps = {
  start: Member;
  family: FamilyData;
  onSave: (member: Member) => Promise<boolean>;
  onCancel: () => void;
  onRemove?: () => Promise<boolean>;
};

function Form({ start, family, onSave, onCancel, onRemove }: FormProps) {
  const [member, setMember] = useState(() => bare(start));
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const change = (update: Partial<Member>) => setMember((now) => ({ ...now, ...update }));

  async function run(work: () => Promise<boolean>) {
    setBusy(true);
    if (!(await work())) setBusy(false);
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(() => onSave({ ...member, name: member.name.trim() }));
      }}
    >
      <label className="block text-sm font-medium">
        Name
        <input
          autoFocus
          required
          maxLength={60}
          value={member.name}
          onChange={(event) => change({ name: event.target.value })}
          className="field mt-1 block w-full max-w-xs text-base font-normal"
        />
      </label>
      <div className="mt-5" role="group" aria-label="Diet">
        <p className="text-sm font-medium">Diet</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {family.diets.map((diet) => (
            <button
              key={diet}
              type="button"
              aria-pressed={member.diet === diet}
              onClick={() => change({ diet })}
              className="chip"
            >
              {title(diet)}
            </button>
          ))}
        </div>
        <p className="mt-2 text-sm text-ink-2">{DIETS[member.diet]}</p>
      </div>
      <div className="mt-5" role="group" aria-label="Allergies">
        <p className="text-sm font-medium">Allergies</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {family.allergens.map((allergen) => {
            const has = member.allergies.includes(allergen);
            return (
              <button
                key={allergen}
                type="button"
                aria-pressed={has}
                onClick={() =>
                  change({
                    allergies: has ? member.allergies.filter((a) => a !== allergen) : [...member.allergies, allergen],
                  })
                }
                className="chip"
              >
                {title(allergen)}
              </button>
            );
          })}
        </div>
      </div>
      {removing ? (
        <div className="mt-6 flex flex-wrap items-center gap-2" role="alert">
          <p className="w-full text-sm">Remove {start.name}? Their ratings go too, and this cannot be undone.</p>
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(onRemove!)}
            className="press h-11 rounded-lg bg-chilli px-5 font-semibold text-white hover:brightness-90"
          >
            Remove {start.name}
          </button>
          <button type="button" onClick={() => setRemoving(false)} className="button-plain h-11">
            Keep
          </button>
        </div>
      ) : (
        <div className="mt-6 flex flex-wrap gap-2">
          <button type="submit" disabled={busy || !member.name.trim()} className="button-main">
            Save
          </button>
          <button type="button" onClick={onCancel} className="button-plain h-11">
            Cancel
          </button>
          {onRemove && (
            <button
              type="button"
              onClick={() => setRemoving(true)}
              className="press ml-auto h-11 rounded-lg px-3 text-sm font-medium text-chilli hover:bg-raised"
            >
              Remove
            </button>
          )}
        </div>
      )}
    </form>
  );
}

function BudgetForm({
  budget,
  onSave,
}: {
  budget: number | null;
  onSave: (budget: number | null) => Promise<boolean>;
}) {
  const [text, setText] = useState(budget === null ? "" : String(budget));
  const wanted = text.trim() ? Number(text) : null;
  const changed = wanted !== budget && (wanted === null || wanted > 0);
  return (
    <form
      className="mt-10 border-t border-line pt-6"
      onSubmit={(event) => {
        event.preventDefault();
        if (changed) void onSave(wanted);
      }}
    >
      <label htmlFor="budget" className="font-semibold">
        Weekly food budget
      </label>
      <p className="text-sm text-ink-2">Your shopping list is compared with it. Leave it empty for no budget.</p>
      <div className="mt-3 flex items-center gap-2">
        <span aria-hidden="true">₹</span>
        <input
          id="budget"
          type="number"
          min="1"
          step="any"
          inputMode="decimal"
          value={text}
          onChange={(event) => setText(event.target.value)}
          className="field w-32 tabular-nums"
        />
        {changed && (
          <button type="submit" className="button-main">
            Save
          </button>
        )}
      </div>
    </form>
  );
}

/** One mark for each saved recipe. The lit ones suit everyone eating today, and follow the switches. */
function Suits({ data }: { data: FamilyData }) {
  return (
    <div className="mt-8 lg:my-auto">
      <p className="title text-7xl tabular-nums lg:text-8xl">
        <Count to={data.suitable} />
      </p>
      <p className="mt-1 max-w-[32ch] text-white/85">
        of {data.recipes} saved recipes suit everyone eating today. Switch someone on or off to see it change.
      </p>
      <div className="mt-6 flex flex-wrap gap-1.5" aria-hidden="true">
        {Array.from({ length: Math.min(data.recipes, 150) }, (_, i) => {
          const lit = i < (data.suitable / data.recipes) * Math.min(data.recipes, 150);
          return (
            <span
              key={i}
              className={`size-4 rounded-full transition-all duration-500 ${lit ? "bg-turmeric" : "scale-75 bg-white/15"}`}
              style={{ transitionDelay: `${i * 12}ms` }}
            />
          );
        })}
      </div>
    </div>
  );
}
