import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Approval } from "../components/Approval";
import { Composer } from "../components/Composer";
import { DishCard } from "../components/DishCard";
import { SmallBowl } from "../components/Food";
import { Count, Rising } from "../components/Moving";
import { nowDoing, type Step, Steps } from "../components/Steps";
import { useWall } from "../components/Shell";
import { Stage } from "../components/Stage";
import { VegMark } from "../components/People";
import { ask, type Bowl, getKitchen, type Kitchen, type Person, type Reply } from "../lib/api";
import { wallFor } from "../lib/look";
import { useTick } from "../lib/still";
import { mealAt, minutes } from "../lib/words";

type Turn = {
  id: number;
  request: string;
  steps: Step[];
  reply: Reply | null;
  problem: string;
};

type Props = {
  /** False while another screen is showing. The chat is kept for when the person comes back. */
  active?: boolean;
  /** Something another screen wants to ask. */
  asked?: { text: string; id: number } | null;
};

export function Cook({ active = true, asked = null }: Props) {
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

  // Other screens change the kitchen, so read it again on every visit.
  useEffect(() => {
    if (active) void loadKitchen();
  }, [active, loadKitchen]);
  useEffect(() => () => stop.current?.abort(), []);

  const handled = useRef(0);
  useEffect(() => {
    if (!asked || handled.current === asked.id) return;
    handled.current = asked.id;
    stop.current?.abort();
    void send(asked.text);
  });

  // On a phone the thali is above the chat, so show it turning first and the answer after.
  const answered = !working;
  useEffect(() => {
    if (!turns.length || !active) return;
    show(stacked() && !answered ? thali.current : latest.current);
  }, [turns.length, answered, active]);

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

  useWall(active ? wall : null);
  const title = working
    ? nowDoing(steps)
    : (dish?.facts.title ?? (!kitchen ? "" : soon.length ? "Use these soon" : "Nothing is about to expire"));

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <h1 className="sr-only">Cook</h1>
      <Stage
        ref={thali}
        bowls={bowls}
        title={title}
        below={dish && !working ? minutes(dish.facts.minutes.total) : ""}
        dish={dish?.facts.title ?? null}
        working={working}
        beat={steps.length}
        passed={passed}
      />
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

        <div className="sticky bottom-16 -mx-4 bg-ground px-4 pb-4 sm:mx-0 sm:px-0 lg:bottom-0 lg:pb-6">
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
              <VegMark diet={p.diet} />
              <span className="font-medium text-ink">{p.name}</span>
              {needs.length > 0 && <span>{needs.join(", ")}</span>}
            </motion.li>
          );
        })}
      </ul>
    </div>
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
