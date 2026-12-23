import { AnimatePresence, motion, useSpring } from "motion/react";
import { useState } from "react";

import { SmallBowl } from "../components/Food";
import { Link } from "../components/Link";
import { Rising } from "../components/Moving";
import { PauseMotion, useWall } from "../components/Shell";
import { Steps, type Step } from "../components/Steps";
import { Thali } from "../components/Thali";
import { Scatter } from "../components/Scatter";
import type { Bowl } from "../lib/api";
import { wallFor } from "../lib/look";
import { useStill, useTick } from "../lib/still";

const bowl = (key: string, name: string, section: string, days: number | null = null, have = 1): Bowl => ({
  key,
  name,
  section,
  share_at_home: have,
  days_left: days,
});

/** Three dishes from our own recipe collection. */
const DISHES = [
  {
    title: "Palak paneer",
    bowls: [
      bowl("spinach", "Spinach", "vegetables", 1),
      bowl("paneer", "Paneer", "dairy and eggs", 3),
      bowl("tomato", "Tomato", "vegetables", 5),
      bowl("onion", "Onion", "vegetables"),
      bowl("green_chilli", "Green chilli", "vegetables"),
      bowl("ginger", "Ginger", "vegetables", null, 0),
      bowl("cumin_seeds", "Cumin seeds", "spices"),
    ],
  },
  {
    title: "Tomato rasam",
    bowls: [
      bowl("tomato", "Tomato", "vegetables", 5),
      bowl("tamarind_paste", "Tamarind paste", "sauces and tins", null, 0),
      bowl("toor_dal", "Toor dal", "pulses"),
      bowl("coriander_leaves", "Coriander", "vegetables", 2),
      bowl("mustard_seeds", "Mustard seeds", "spices"),
      bowl("dry_red_chilli", "Red chilli", "spices"),
    ],
  },
  {
    title: "Gujarati kadhi",
    bowls: [
      bowl("curd", "Curd", "dairy and eggs", 3),
      bowl("besan", "Besan", "grains and flours"),
      bowl("jaggery", "Jaggery", "baking and sweeteners", null, 0),
      bowl("curry_leaves", "Curry leaves", "vegetables"),
      bowl("ghee", "Ghee", "dairy and eggs"),
      bowl("cinnamon", "Cinnamon", "spices", null, 0),
    ],
  },
];

const EXAMPLE: Step[] = [
  { kind: "tool", tool: "expiring_soon" },
  { kind: "tool", tool: "search_recipes" },
  { kind: "checks", checks: { allergens: false, diet: true, time: true } },
  { kind: "retry" },
  { kind: "checks", checks: { allergens: true, diet: true, time: true } },
];

export function Landing() {
  const still = useStill();
  const [pointed, setPointed] = useState<string | null>(null);
  const dish = DISHES[useTick(5200, !still && !pointed) % DISHES.length]!;
  useWall(wallFor(dish.bowls));
  const x = useSpring(0, { stiffness: 90, damping: 18 });
  const y = useSpring(0, { stiffness: 90, damping: 18 });

  return (
    <>
      <section
        className="relative flex min-h-dvh flex-col overflow-hidden bg-wall px-4 text-white sm:px-10"
        onPointerMove={(event) => {
          if (still || event.pointerType !== "mouse") return;
          x.set((event.clientX / window.innerWidth) * 2 - 1);
          y.set((event.clientY / window.innerHeight) * 2 - 1);
        }}
      >
        <Scatter bowls={dish.bowls} x={x} y={y} />
        <header className="relative flex items-center justify-between py-4">
          <p className="title text-xl">SousChef</p>
          <PauseMotion />
        </header>
        <div className="relative mx-auto grid w-full max-w-[82rem] flex-1 items-center gap-8 pb-10 lg:grid-cols-2 lg:gap-16">
          <div>
            <h1 className="title text-5xl leading-[1.05] sm:text-6xl xl:text-7xl">
              <Rising text="Know what to cook tonight" />
            </h1>
            <p className="mt-5 max-w-[42ch] text-lg leading-7 text-white/90">
              SousChef looks at what is in your kitchen, who is eating, your time and your budget. Then it picks a dish
              that suits everyone.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/cook" className="button-main h-12 px-6 outline-white">
                Try the sample kitchen
              </Link>
              <a
                href="#how"
                className="press inline-flex h-12 items-center rounded-lg px-4 font-semibold outline-white hover:bg-white/10"
              >
                See how it works
              </a>
            </div>
          </div>
          <div>
            <Thali
              bowls={dish.bowls}
              working={false}
              beat={0}
              passed={null}
              focus={pointed}
              onFocus={setPointed}
              x={x}
              y={y}
            >
              <AnimatePresence mode="wait" initial={false}>
                <motion.p
                  key={dish.title}
                  className="title text-lg leading-tight text-ink sm:text-2xl"
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -12 }}
                  transition={{ duration: 0.2 }}
                >
                  {dish.title}
                </motion.p>
              </AnimatePresence>
            </Thali>
          </div>
        </div>
      </section>

      <div id="how" className="mx-auto max-w-[72rem] space-y-24 px-4 py-24 sm:px-10">
        <Part
          title="It starts with what will not last"
          text="Each bowl on the thali is a real ingredient. The ring shows how many days it should last, and a dashed bowl is something to buy."
        >
          <ul className="flex flex-wrap justify-center gap-6">
            {[...DISHES[0]!.bowls.slice(0, 3), DISHES[0]!.bowls[5]!].map((b, i) => (
              <motion.li
                key={b.key}
                className="text-center"
                initial={{ opacity: 0, y: -50 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.6 }}
                transition={{ type: "spring", stiffness: 240, damping: 17, delay: i * 0.12 }}
              >
                <SmallBowl food={b.key} section={b.section} have={b.share_at_home} days={b.days_left} size={104} />
                <p className="mt-2 font-medium">{b.name}</p>
                <p className="text-sm text-ink-2">
                  {b.share_at_home ? `about ${b.days_left} ${b.days_left === 1 ? "day" : "days"}` : "to buy"}
                </p>
              </motion.li>
            ))}
          </ul>
        </Part>
        <Part
          flip
          title="The AI chooses, and code checks"
          text="Allergies, diets, time and budget are checked by plain code on every dish. If one fails, the agent has to choose again, and you see it happen."
        >
          <Example />
        </Part>
        <Part
          title="Nothing is saved until you say so"
          text="SousChef prepares your shopping list and shows it first. You choose what to keep, and one press takes it all back."
        >
          <div className="mx-auto max-w-sm rounded-2xl border border-line bg-card p-5" aria-hidden="true">
            <p className="font-semibold">Save these changes?</p>
            {["Ginger, 5 g", "Garlic, 12 g"].map((line, i) => (
              <p
                key={line}
                className="mt-3 flex items-center gap-3 border-t border-line pt-3 text-sm first-of-type:border-0"
              >
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 20 20"
                  fill="none"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <rect x="1" y="1" width="18" height="18" rx="4" className="fill-wall" />
                  <motion.path
                    d="M5.5 10.4 L8.8 13.5 L14.5 7"
                    stroke="white"
                    strokeWidth="2"
                    initial={{ pathLength: 0 }}
                    whileInView={{ pathLength: 1 }}
                    viewport={{ once: true }}
                    transition={{ duration: 0.4, delay: 0.4 + i * 0.25 }}
                  />
                </svg>
                Add to the shopping list: {line}
              </p>
            ))}
            <p className="mt-5 inline-flex h-11 items-center rounded-lg bg-turmeric px-5 font-semibold">
              Save 2 changes
            </p>
          </div>
        </Part>
      </div>

      <footer className="bg-wall px-4 py-16 text-center text-white sm:px-10">
        <p className="title text-4xl">The sample kitchen is ready</p>
        <p className="mx-auto mt-2 max-w-[46ch] text-white/85">
          A made-up family of four, with different diets and one peanut allergy. No sign-in needed.
        </p>
        <Link href="/cook" className="button-main mt-6 h-12 px-6 outline-white">
          Try the sample kitchen
        </Link>
      </footer>
    </>
  );
}

function Part({
  title,
  text,
  flip = false,
  children,
}: {
  title: string;
  text: string;
  flip?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section className="grid items-center gap-10 lg:grid-cols-2 lg:gap-20">
      <div className={flip ? "lg:order-2" : ""}>
        <h2 className="title text-3xl leading-tight text-wall sm:text-4xl">{title}</h2>
        <p className="mt-3 max-w-[46ch] text-ink-2">{text}</p>
      </div>
      <div>{children}</div>
    </section>
  );
}

/** The steps of one request, appearing as they do on the Cook screen. */
function Example() {
  const still = useStill();
  const [seen, setSeen] = useState(false);
  const count = useTick(1000, seen && !still);
  const shown = still ? EXAMPLE.length : Math.min(count, EXAMPLE.length);
  return (
    <motion.div
      className="mx-auto min-h-64 max-w-md rounded-2xl border border-line bg-card p-6"
      onViewportEnter={() => setSeen(true)}
      viewport={{ once: true, amount: 0.6 }}
    >
      <p className="mb-3 text-sm text-ink-3">An example</p>
      <Steps steps={EXAMPLE.slice(0, shown)} working={shown < EXAMPLE.length} />
    </motion.div>
  );
}
