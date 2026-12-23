import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Approval } from "../components/Approval";
import { Composer } from "../components/Composer";
import { DishCard } from "../components/DishCard";
import { nowDoing, type Step, Steps } from "../components/Steps";
import { Thali } from "../components/Thali";
import { ask, type Bowl, getKitchen, type Kitchen, type Person, type Reply } from "../lib/api";
import { daysLeft, minutes } from "../lib/words";

type Turn = {
  id: number;
  request: string;
  steps: Step[];
  reply: Reply | null;
  problem: string;
};

export function Cook() {
  const [kitchen, setKitchen] = useState<Kitchen | null>(null);
  const [kitchenProblem, setKitchenProblem] = useState("");
  const [chat, setChat] = useState(() => crypto.randomUUID());
  const [turns, setTurns] = useState<Turn[]>([]);
  const [working, setWorking] = useState(false);
  const [selected, setSelected] = useState<{ turn: number; dish: number } | null>(null);
  const stop = useRef<AbortController | null>(null);
  const latest = useRef<HTMLDivElement>(null);
  const thali = useRef<HTMLElement>(null);

  const loadKitchen = useCallback(async () => {
    try {
      setKitchen(await getKitchen());
      setKitchenProblem("");
    } catch (error) {
      setKitchenProblem(error instanceof Error ? error.message : "The kitchen could not be loaded.");
    }
  }, []);

  useEffect(() => {
    void loadKitchen();
    return () => stop.current?.abort();
  }, [loadKitchen]);

  // On a phone the thali is above the chat, so show it turning first and the answer after.
  const answered = !working;
  useEffect(() => {
    if (!turns.length) return;
    show(stacked() && !answered ? thali.current : latest.current);
  }, [turns.length, answered]);

  async function send(request: string) {
    const id = Date.now();
    const control = new AbortController();
    stop.current = control;
    const change = (update: (turn: Turn) => Turn) =>
      setTurns((all) => all.map((turn) => (turn.id === id ? update(turn) : turn)));
    const addStep = (step: Step) => change((t) => ({ ...t, steps: [...t.steps, step] }));

    setTurns((all) => [...all, { id, request, steps: [], reply: null, problem: "" }]);
    setWorking(true);
    try {
      for await (const { event, data } of ask(chat, request, control.signal)) {
        if (event === "step") addStep({ kind: "tool", tool: data.tool });
        else if (event === "checks") addStep({ kind: "checks", checks: data });
        else if (event === "retry") addStep({ kind: "retry" });
        else if (event === "problem") change((t) => ({ ...t, problem: data.message }));
        else {
          change((t) => ({ ...t, reply: data }));
          if (data.dishes.length) setSelected({ turn: id, dish: 0 });
        }
      }
    } catch (error) {
      const stopped = control.signal.aborted;
      change((t) => ({
        ...t,
        problem: stopped ? "Stopped." : error instanceof Error ? error.message : "That did not work.",
      }));
    } finally {
      if (stop.current === control) setWorking(false);
    }
  }

  function startAgain() {
    stop.current?.abort();
    stop.current = null;
    setWorking(false);
    setTurns([]);
    setSelected(null);
    setChat(crypto.randomUUID());
    void loadKitchen();
  }

  const dish = turns.find((t) => t.id === selected?.turn)?.reply?.dishes[selected!.dish] ?? null;
  const soon: Bowl[] = (kitchen?.use_soon ?? []).map((item) => ({
    key: item.ingredient ?? item.name,
    name: item.name,
    section: item.section ?? "",
    share_at_home: 1,
    days_left: item.days_left,
  }));
  const bowls = dish ? dish.bowls : soon;
  const limits = turns.findLast((t) => t.reply)?.reply?.limits ?? [];

  return (
    <div className="mx-auto flex min-h-dvh max-w-[88rem] flex-col px-4 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 py-4">
        <h1 className="title text-lg">SousChef</h1>
        {kitchen && <Eating people={kitchen.people} />}
      </header>

      <div className="grid flex-1 gap-x-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <section ref={thali} className="pb-6 lg:sticky lg:top-0 lg:flex lg:h-[calc(100dvh-4rem)] lg:flex-col lg:justify-center" aria-label="On the thali">
          <Thali bowls={bowls} working={working}>
            {working ? (
              <p className="title text-lg leading-tight sm:text-2xl">{nowDoing(turns.at(-1)?.steps ?? [])}</p>
            ) : dish ? (
              <>
                <h2 className="title text-lg leading-tight sm:text-2xl">{dish.facts.title}</h2>
                <p className="mt-1 text-sm tabular-nums text-ink-2">{minutes(dish.facts.minutes.total)}</p>
              </>
            ) : kitchen ? (
              <h2 className="title text-lg leading-tight sm:text-2xl">
                {soon.length ? "Use these soon" : "Nothing is about to expire"}
              </h2>
            ) : null}
          </Thali>
          <Legend bowls={bowls} dish={dish?.facts.title ?? null} />
        </section>

        <section className="flex flex-col lg:pt-[12vh]" aria-label="Chat">
          <div className="flex-1 space-y-12 pb-10">
            {kitchenProblem && (
              <div role="alert" className="rounded-xl border border-line bg-card p-5">
                <p>{kitchenProblem}</p>
                <button type="button" onClick={loadKitchen} className="press mt-4 h-10 rounded-lg border border-line bg-raised px-4 text-sm font-medium hover:bg-ground">
                  Try again
                </button>
              </div>
            )}
            {!turns.length && !kitchenProblem && <Start kitchen={kitchen} onAsk={send} />}
            {turns.map((turn, i) => (
              <div key={turn.id} ref={i === turns.length - 1 ? latest : null} className="scroll-mt-6 space-y-5">
                <p className="title text-2xl leading-8 text-pretty wrap-anywhere">{turn.request}</p>
                <Steps steps={turn.steps} working={working && i === turns.length - 1} />
                {turn.problem && (
                  <p role="alert" className="text-chilli">
                    {turn.problem}
                  </p>
                )}
                {turn.reply && (
                  <motion.div className="space-y-5" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
                    <p className="max-w-[62ch] whitespace-pre-line">{turn.reply.reply}</p>
                    {turn.reply.warnings.map((warning) => (
                      <p key={warning} className="max-w-[62ch] text-sm text-chilli">
                        {warning}
                      </p>
                    ))}
                    {turn.reply.dishes.length > 0 && (
                      <ol className="space-y-3">
                        {turn.reply.dishes.map((d, n) => (
                          <DishCard
                            key={d.facts.id}
                            dish={d}
                            notes={d.facts.notes.filter((note) => !sharedNotes(turn.reply!).includes(note))}
                            selected={selected?.turn === turn.id && selected.dish === n}
                            onSelect={() => {
                              setSelected({ turn: turn.id, dish: n });
                              if (stacked()) show(thali.current);
                            }}
                            onChoose={
                              n > 0 && i === turns.length - 1 && !working
                                ? () => void send(`Let's make ${d.facts.title}`)
                                : null
                            }
                          />
                        ))}
                      </ol>
                    )}
                    {sharedNotes(turn.reply).map((note) => (
                      <p key={note} className="text-sm text-ink-2">
                        {note}
                      </p>
                    ))}
                    {turn.reply.batch && (
                      <Approval
                        chat={chat}
                        batch={turn.reply.batch}
                        proposals={turn.reply.proposals}
                        active={i === turns.length - 1}
                        dish={turn.reply.dishes.length > 1 ? turn.reply.dishes[0]!.facts.title : null}
                        onSaved={() => void loadKitchen()}
                      />
                    )}
                    <p className="text-xs tabular-nums text-ink-3">
                      {turn.reply.seconds} s, {turn.reply.tokens.toLocaleString("en-IN")} tokens
                    </p>
                  </motion.div>
                )}
              </div>
            ))}
          </div>

          <div className="sticky bottom-0 -mx-4 bg-ground px-4 pb-4 sm:mx-0 sm:px-0 sm:pb-6">
            {turns.length > 0 && (
              <div className="flex items-center justify-between gap-4 pb-2 text-sm text-ink-2">
                <p>{limits.length > 0 && `Keeping to: ${limits.join(", ")}`}</p>
                <button type="button" onClick={startAgain} className="press h-9 shrink-0 rounded-lg px-3 font-medium text-ink hover:bg-raised">
                  New chat
                </button>
              </div>
            )}
            <Composer working={working} onAsk={send} onStop={() => stop.current?.abort()} />
          </div>
        </section>
      </div>
    </div>
  );
}

/** On a phone the thali is above the chat instead of beside it. */
const stacked = () => !window.matchMedia("(min-width: 64rem)").matches;

function show(element: HTMLElement | null) {
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  element?.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
}

/** Notes that every suggested dish has. */
function sharedNotes({ dishes }: Reply): string[] {
  return dishes[0]?.facts.notes.filter((note) => dishes.every((d) => d.facts.notes.includes(note))) ?? [];
}

function Eating({ people }: { people: Person[] }) {
  const eating = people.filter((p) => p.eating_today);
  const shown = eating.length ? eating : people;
  return (
    <p className="text-sm text-ink-2">
      Cooking for{" "}
      {shown.map((p, i) => {
        const needs = [p.diet !== "any" && p.diet, ...p.allergies.map((a) => `no ${a.replaceAll("_", " ")}`)].filter(Boolean);
        return (
          <span key={p.name}>
            {i > 0 && ", "}
            <span className="text-ink">{p.name}</span>
            {needs.length > 0 && ` (${needs.join(", ")})`}
          </span>
        );
      })}
    </p>
  );
}

function Start({ kitchen, onAsk }: { kitchen: Kitchen | null; onAsk: (request: string) => void }) {
  const first = kitchen?.use_soon[0]?.name.toLowerCase();
  const ideas = [
    "What can I cook tonight?",
    "Dinner under ₹200 in 30 minutes",
    ...(first ? [`Something that uses up the ${first}`] : []),
  ];
  return (
    <div>
      <h2 className="title text-4xl leading-tight sm:text-5xl">What should we cook?</h2>
      <p className="mt-3 max-w-[48ch] text-ink-2">
        Say what you feel like, how long you have, and what to leave out. Every dish is checked against your family's
        diets and allergies first.
      </p>
      <ul className="mt-8 border-t border-line">
        {ideas.map((idea) => (
          <li key={idea} className="border-b border-line">
            <button type="button" onClick={() => onAsk(idea)} className="press w-full py-3 text-left font-medium hover:bg-raised">
              {idea}
            </button>
          </li>
        ))}
      </ul>
      {!!kitchen?.past_their_date.length && (
        <p className="mt-6 text-sm text-chilli">
          Past the estimated date, so do not use: {kitchen.past_their_date.map((i) => i.name).join(", ")}
        </p>
      )}
    </div>
  );
}

/** What the drawing means, and the same facts in words. */
function Legend({ bowls, dish }: { bowls: Bowl[]; dish: string | null }) {
  if (!bowls.length) return null;
  const home = bowls.filter((b) => b.share_at_home === 1);
  const buy = bowls.filter((b) => b.share_at_home < 1);
  const rest = bowls.slice(8);
  return (
    <div className="mx-auto mt-4 max-w-[36rem] text-center text-xs text-ink-3">
      <p>Full bowl: at home. {dish && "Dashed: to buy. "}Ring: days left out of 7, an estimate</p>
      {rest.length > 0 && <p className="mt-1">Also {dish ? "needed" : "to use"}: {rest.map((b) => b.name).join(", ")}</p>}
      <div className="sr-only">
        <h3>{dish ? `Ingredients for ${dish}` : "Food to use soon"}</h3>
        <ul>
          {[...buy, ...home].map((b) => (
            <li key={b.key}>
              {b.name}: {b.share_at_home === 1 ? "at home" : b.share_at_home > 0 ? "some at home, buy more" : "to buy"}
              {b.share_at_home > 0 && b.days_left !== null && b.days_left <= 7 && `, ${daysLeft(b.days_left)} left, an estimate`}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
