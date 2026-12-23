import { AnimatePresence, motion, MotionConfig, useSpring } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Approval } from "../components/Approval";
import { Composer } from "../components/Composer";
import { DishCard } from "../components/DishCard";
import { SmallBowl } from "../components/Food";
import { Count, Rising } from "../components/Moving";
import { Scatter } from "../components/Scatter";
import { nowDoing, type Step, Steps } from "../components/Steps";
import { onPlate, Thali } from "../components/Thali";
import { ask, type Bowl, getKitchen, type Kitchen, type Person, type Reply } from "../lib/api";
import { wallFor } from "../lib/look";
import { Still, useStillSetting, useTick } from "../lib/still";
import { daysLeft, mealAt, minutes, useBy } from "../lib/words";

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
  const [still, toggleStill] = useStillSetting();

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
        else if (event === "found")
          change((t) => {
            const at = t.steps.findLastIndex((s) => s.kind === "tool" && s.tool === data.tool && !s.found);
            return { ...t, steps: t.steps.map((s, i) => (i === at ? { ...s, found: data } : s)) };
          });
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

  const steps = turns.at(-1)?.steps ?? [];
  const last = steps.at(-1);
  const passed =
    !working || !last
      ? null
      : last.kind === "retry"
        ? false
        : last.kind === "checks"
          ? Object.values(last.checks).every(Boolean)
          : null;
  const wall = passed === false ? "chilli" : dish && !working ? wallFor(bowls) : "peacock";

  // Before a dish is chosen the middle of the thali names one bowl after another. Pointing at a bowl
  // names that one instead.
  const [pointed, setPointed] = useState<string | null>(null);
  const plate = onPlate(bowls);
  const touring = !still && !working && !dish && !pointed && plate.length > 0;
  const tour = useTick(2800, touring);
  const named =
    plate.find((b) => b.key === pointed) ?? (touring && tour > 0 ? plate[(tour - 1) % plate.length] : undefined);

  const x = useSpring(0, { stiffness: 90, damping: 18 });
  const y = useSpring(0, { stiffness: 90, damping: 18 });
  function lean(event: React.PointerEvent<HTMLElement>) {
    if (still || event.pointerType !== "mouse") return;
    const box = event.currentTarget.getBoundingClientRect();
    x.set(((event.clientX - box.left) / box.width) * 2 - 1);
    y.set(((event.clientY - box.top) / box.height) * 2 - 1);
  }
  function straighten() {
    x.set(0);
    y.set(0);
  }

  const middle = working
    ? { key: nowDoing(steps), title: nowDoing(steps), below: "" }
    : named
      ? {
          key: named.key,
          title: named.name.split(/[,(]/)[0]!,
          below: named.share_at_home > 0 ? useBy(named.days_left) : "to buy",
        }
      : dish
        ? { key: `dish ${dish.facts.id}`, title: dish.facts.title, below: minutes(dish.facts.minutes.total) }
        : kitchen
          ? { key: "start", title: soon.length ? "Use these soon" : "Nothing is about to expire", below: "" }
          : null;

  return (
    <Still value={still}>
      <MotionConfig
        reducedMotion={still ? "always" : "never"}
        transition={{ duration: 0.36, ease: [0.22, 1, 0.36, 1] }}
      >
        <div
          className="wall-host grid min-h-dvh lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]"
          data-wall={wall}
          data-still={still ? "" : undefined}
        >
          <section
            ref={thali}
            className="relative flex flex-col overflow-hidden bg-wall px-4 pb-6 text-white sm:px-8 lg:sticky lg:top-0 lg:h-dvh"
            aria-label="On the thali"
            onPointerMove={lean}
            onPointerLeave={straighten}
          >
            <Scatter bowls={plate} x={x} y={y} />
            <header className="relative flex items-center justify-between gap-4 py-4">
              <h1 className="title text-xl">SousChef</h1>
              <button
                type="button"
                onClick={toggleStill}
                aria-pressed={still}
                className="press h-9 rounded-lg px-3 text-sm font-medium outline-white hover:bg-white/15"
              >
                {still ? "Play motion" : "Pause motion"}
              </button>
            </header>
            <div className="relative my-auto">
              <Thali
                bowls={bowls}
                working={working}
                beat={steps.length}
                passed={passed}
                focus={named?.key ?? null}
                onFocus={setPointed}
                x={x}
                y={y}
              >
                <AnimatePresence mode="wait" initial={false}>
                  {middle && (
                    <motion.div
                      key={middle.key}
                      className="text-ink"
                      initial={{ opacity: 0, y: 12 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -12 }}
                      transition={{ duration: 0.2 }}
                    >
                      <h2 className="title text-lg leading-tight sm:text-2xl">{middle.title}</h2>
                      {middle.below && <p className="mt-1 text-sm tabular-nums text-ink-2">{middle.below}</p>}
                    </motion.div>
                  )}
                </AnimatePresence>
              </Thali>
              <Legend bowls={bowls} dish={dish?.facts.title ?? null} />
            </div>
          </section>

          <section
            className="mx-auto flex w-full max-w-[46rem] flex-col px-4 pt-6 sm:px-8 lg:px-12 lg:pt-8"
            aria-label="Chat"
          >
            {kitchen && <Eating people={kitchen.people} />}
            <div className="flex-1 space-y-12 pt-8 pb-10 lg:pt-[9vh]">
              {kitchenProblem && (
                <div role="alert" className="rounded-xl border border-line bg-card p-5">
                  <p>{kitchenProblem}</p>
                  <button
                    type="button"
                    onClick={loadKitchen}
                    className="press mt-4 h-10 rounded-lg border border-line bg-raised px-4 text-sm font-medium hover:bg-ground"
                  >
                    Try again
                  </button>
                </div>
              )}
              {!turns.length && !kitchenProblem && <Start kitchen={kitchen} onAsk={send} />}
              {turns.map((turn, i) => (
                <div key={turn.id} ref={i === turns.length - 1 ? latest : null} className="scroll-mt-6 space-y-5">
                  <p className="title text-3xl leading-9 text-pretty text-wall wrap-anywhere">
                    <Rising text={turn.request} />
                  </p>
                  <Steps steps={turn.steps} working={working && i === turns.length - 1} />
                  {turn.problem && (
                    <p role="alert" className="text-chilli">
                      {turn.problem}
                    </p>
                  )}
                  {turn.reply && (
                    <div className="space-y-5">
                      <motion.p
                        className="max-w-[62ch] whitespace-pre-line"
                        initial={{ opacity: 0, clipPath: "inset(0 100% 0 0)" }}
                        animate={{ opacity: 1, clipPath: "inset(0 0% 0 0)" }}
                        transition={{ duration: 0.7 }}
                      >
                        {turn.reply.reply}
                      </motion.p>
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
                              index={n}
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
                    </div>
                  )}
                </div>
              ))}
            </div>

            <div className="sticky bottom-0 -mx-4 bg-ground px-4 pb-4 sm:mx-0 sm:px-0 sm:pb-6">
              {turns.length > 0 && (
                <div className="flex items-center justify-between gap-4 pb-2 text-sm text-ink-2">
                  <p>{limits.length > 0 && `Keeping to: ${limits.join(", ")}`}</p>
                  <button
                    type="button"
                    onClick={startAgain}
                    className="press h-9 shrink-0 rounded-lg px-3 font-medium text-ink hover:bg-raised"
                  >
                    New chat
                  </button>
                </div>
              )}
              <Composer working={working} hints={hintsFor(kitchen)} onAsk={send} onStop={() => stop.current?.abort()} />
            </div>
          </section>
        </div>
      </MotionConfig>
    </Still>
  );
}

const sentence = (text: string) => text[0]!.toUpperCase() + text.slice(1);

/** Ideas made from what is really in the kitchen and what time it is. */
function hintsFor(kitchen: Kitchen | null): string[] {
  const [first, second] = (kitchen?.use_soon ?? []).map((item) => item.name.toLowerCase());
  const meal = mealAt(new Date().getHours());
  return [
    `What can I make for ${meal}?`,
    ...(first ? [`Use up the ${first}, no onion`] : []),
    `${sentence(meal)} for four, under ₹200`,
    ...(second ? [`Something quick with ${second}`] : []),
    "We finished the milk",
  ];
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
    <div className="flex flex-wrap items-center gap-x-2 gap-y-2 text-sm text-ink-2">
      <p>Cooking for</p>
      <ul className="contents">
        {shown.map((p, i) => {
          const needs = [p.diet !== "any" && p.diet, ...p.allergies.map((a) => `no ${a.replaceAll("_", " ")}`)].filter(
            Boolean,
          );
          return (
            <motion.li
              key={p.name}
              className="flex items-center gap-1.5 rounded-lg border border-line bg-card px-2.5 py-1"
              initial={{ opacity: 0, y: -14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ type: "spring", stiffness: 300, damping: 22, delay: 0.1 + i * 0.08 }}
            >
              {MEATLESS.has(p.diet) && <VegMark />}
              <span className="font-medium text-ink">{p.name}</span>
              {needs.length > 0 && <span>{needs.join(", ")}</span>}
            </motion.li>
          );
        })}
      </ul>
    </div>
  );
}

const MEATLESS = new Set(["veg", "eggless", "jain", "vegan"]);

/** The green dot in a square that Indian food packets carry. */
function VegMark() {
  return (
    <svg width="13" height="13" viewBox="0 0 13 13" className="shrink-0 text-leaf" aria-hidden="true">
      <rect x="0.9" y="0.9" width="11.2" height="11.2" rx="1.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <circle cx="6.5" cy="6.5" r="3" fill="currentColor" />
    </svg>
  );
}

/** A clock that shows the real time. */
function Clock() {
  useTick(20_000, true);
  const now = new Date();
  const hand = (turn: number, length: number) => {
    const angle = turn * Math.PI * 2;
    return `M18 18 L${18 + Math.sin(angle) * length} ${18 - Math.cos(angle) * length}`;
  };
  return (
    <svg width="36" height="36" viewBox="0 0 36 36" className="shrink-0" aria-hidden="true">
      <circle cx="18" cy="18" r="17" className="fill-turmeric" />
      <path
        d={hand((now.getHours() % 12) / 12 + now.getMinutes() / 720, 8)}
        className="stroke-ink"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path d={hand(now.getMinutes() / 60, 12)} className="stroke-ink" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function Rupee() {
  return (
    <span
      className="grid size-9 shrink-0 place-items-center rounded-full bg-chilli text-lg font-semibold text-white"
      aria-hidden="true"
    >
      ₹
    </span>
  );
}

function Start({ kitchen, onAsk }: { kitchen: Kitchen | null; onAsk: (request: string) => void }) {
  const meal = mealAt(new Date().getHours());
  const soon = kitchen?.use_soon ?? [];
  const today = soon.filter((item) => item.days_left !== null && item.days_left <= 1).length;
  const ideas = [
    { text: `What can I cook for ${meal}?`, icon: <Clock /> },
    ...soon.slice(0, 2).map((item) => ({
      text: `Something that uses up the ${item.name.toLowerCase()}`,
      icon: <SmallBowl food={item.ingredient ?? item.name} section={item.section} />,
    })),
    { text: `${sentence(meal)} under ₹200 in 30 minutes`, icon: <Rupee /> },
  ];
  return (
    <div>
      <h2 className="title text-4xl leading-tight text-wall sm:text-5xl">
        <Rising text={`What should we cook for ${meal}?`} delay={0.15} />
      </h2>
      <p className="mt-4 max-w-[48ch] text-ink-2">
        {soon.length > 0 && (
          <>
            <strong className="font-semibold tabular-nums text-ink">
              <Count to={soon.length} /> {soon.length === 1 ? "thing" : "things"}
            </strong>{" "}
            in your kitchen should be used this week
            {today > 0 && (
              <>
                ,{" "}
                <strong className="font-semibold tabular-nums text-chilli">
                  <Count to={today} /> by tomorrow
                </strong>
              </>
            )}
            .{" "}
          </>
        )}
        Every dish is checked against your family's diets and allergies first.
      </p>
      <ul className="mt-8 space-y-2">
        {ideas.map(({ text, icon }, i) => (
          <motion.li
            key={text}
            initial={{ opacity: 0, x: 40 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ type: "spring", stiffness: 200, damping: 24, delay: 0.3 + i * 0.09 }}
          >
            <button
              type="button"
              onClick={() => onAsk(text)}
              className="press group flex w-full items-center gap-4 rounded-2xl border border-line bg-card px-4 py-3 text-left font-medium hover:border-wall"
            >
              <span className="transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-12">
                {icon}
              </span>
              <span className="flex-1">{text}</span>
              <svg
                width="18"
                height="18"
                viewBox="0 0 18 18"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="shrink-0 text-ink-3 transition-transform duration-300 group-hover:translate-x-1 group-hover:text-wall"
                aria-hidden="true"
              >
                <path d="M3 9 H15 M10 4 L15 9 L10 14" />
              </svg>
            </button>
          </motion.li>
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
    <div className="mx-auto mt-4 max-w-[26rem] text-pretty text-center text-xs text-white/85">
      <p>Full bowl: at home. {dish && "Dashed: to buy. "}Ring: days left out of 7, an estimate</p>
      {rest.length > 0 && (
        <p className="mt-1">
          Also {dish ? "needed" : "to use"}: {rest.map((b) => b.name).join(", ")}
        </p>
      )}
      <div className="sr-only">
        <h3>{dish ? `Ingredients for ${dish}` : "Food to use soon"}</h3>
        <ul>
          {[...buy, ...home].map((b) => (
            <li key={b.key}>
              {b.name}: {b.share_at_home === 1 ? "at home" : b.share_at_home > 0 ? "some at home, buy more" : "to buy"}
              {b.share_at_home > 0 &&
                b.days_left !== null &&
                b.days_left <= 7 &&
                `, ${daysLeft(b.days_left)} left, an estimate`}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
