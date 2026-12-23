import { AnimatePresence, motion, MotionConfig } from "motion/react";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { type Done, undo } from "../lib/api";
import { said } from "../lib/load";
import { type Wall, WALLS } from "../lib/look";
import { usePath } from "../lib/route";
import { Still, useStillSetting } from "../lib/still";
import { Link } from "./Link";

type Tools = {
  paint: (wall: Wall) => void;
  /** Says what happened, and offers to take it back. */
  tell: (done: Done, onUndone?: () => void) => void;
  warn: (message: string) => void;
  toggleStill: () => void;
};
const Shared = createContext<Tools>({ paint() {}, tell() {}, warn() {}, toggleStill() {} });
export const useShell = () => useContext(Shared);

/** The colour of the wall while this screen is showing. Nothing leaves it to another screen. */
export function useWall(wall: Wall | null) {
  const { paint } = useShell();
  useEffect(() => {
    if (wall) paint(wall);
  }, [wall, paint]);
}

type Note = { id: number; message: string; problem: boolean; batch: string | null; onUndone?: () => void };

export function Shell({ children }: { children: ReactNode }) {
  const [still, toggleStill] = useStillSetting();
  const [wall, paint] = useState<Wall>("peacock");
  const [note, setNote] = useState<Note | null>(null);
  const count = useRef(0);
  const path = usePath();
  const landing = path === "/";

  // A new screen starts at its top for the keyboard and screen readers too.
  const main = useRef<HTMLElement>(null);
  const before = useRef(path);
  useEffect(() => {
    if (before.current !== path) main.current?.focus({ preventScroll: true });
    before.current = path;
  }, [path]);

  const tell = useCallback<Tools["tell"]>(
    ({ message, batch }, onUndone) => setNote({ id: ++count.current, message, problem: false, batch, onUndone }),
    [],
  );
  const warn = useCallback(
    (message: string) => setNote({ id: ++count.current, message, problem: true, batch: null }),
    [],
  );
  const tools = useMemo(() => ({ paint, tell, warn, toggleStill }), [tell, warn, toggleStill]);

  // The colour round a phone's screen follows the wall too.
  useEffect(() => {
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", WALLS[wall]);
  }, [wall]);

  return (
    <Still value={still}>
      <MotionConfig
        reducedMotion={still ? "always" : "never"}
        transition={{ duration: 0.36, ease: [0.22, 1, 0.36, 1] }}
      >
        <Shared value={tools}>
          <div
            className={`wall-host min-h-dvh ${landing ? "" : "lg:grid lg:grid-cols-[5.5rem_minmax(0,1fr)]"}`}
            data-wall={wall}
            data-still={still ? "" : undefined}
          >
            {!landing && <Rail path={path} />}
            <main ref={main} tabIndex={-1} className={`outline-none ${landing ? "" : "pb-16 lg:pb-0"}`}>
              {children}
            </main>
            <Toast note={note} onClose={() => setNote(null)} />
          </div>
        </Shared>
      </MotionConfig>
    </Still>
  );
}

function Toast({ note, onClose }: { note: Note | null; onClose: () => void }) {
  const { tell, warn } = useShell();
  const [busy, setBusy] = useState(false);

  async function takeBack({ batch, onUndone }: Note) {
    setBusy(true);
    try {
      await undo(batch!);
      tell({ message: "Undone.", batch: null });
      onUndone?.();
    } catch (problem) {
      warn(said(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="pointer-events-none fixed inset-x-4 bottom-20 z-30 flex justify-center lg:bottom-6"
      aria-live="polite"
    >
      <AnimatePresence mode="wait">
        {note && (
          <motion.div
            key={note.id}
            className={`pointer-events-auto flex min-h-12 max-w-lg items-center gap-2 rounded-xl py-1.5 pr-2 pl-4 text-white shadow-[0_12px_32px_rgb(0_0_0/0.28)] ${note.problem ? "bg-chilli" : "bg-ink"}`}
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 12, transition: { duration: 0.15 } }}
          >
            <p className="flex-1 text-sm">{note.message}</p>
            {note.batch && (
              <button
                type="button"
                disabled={busy}
                onClick={() => takeBack(note)}
                className="press h-9 rounded-lg px-3 text-sm font-semibold text-turmeric outline-white hover:bg-white/10"
              >
                Undo
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="press grid size-9 place-items-center rounded-lg outline-white hover:bg-white/10"
            >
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
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

const PAGES = [
  // Each is drawn from above, like everything on the thali.
  {
    path: "/cook",
    name: "Cook",
    icon: "M12 3 a9 9 0 1 0 0.01 0 M8.5 9 a2 2 0 1 0 0.01 0 M15.5 9 a2 2 0 1 0 0.01 0 M12 14.5 a2 2 0 1 0 0.01 0",
  },
  {
    path: "/recipes",
    name: "Recipes",
    icon: "M5 4 h11 a3 3 0 0 1 3 3 v13 H8 a3 3 0 0 1 -3 -3 z M5 17 a3 3 0 0 1 3 -3 h11 M9 8 h6",
  },
  {
    path: "/pantry",
    name: "Pantry",
    icon: "M7 3 h10 v3 h-10 z M6 6 h12 a1 1 0 0 1 1 1 v12 a2 2 0 0 1 -2 2 H7 a2 2 0 0 1 -2 -2 V7 a1 1 0 0 1 1 -1 z M5 13 h14",
  },
  {
    path: "/shopping",
    name: "Shopping",
    icon: "M5 8 h14 l-1.2 11 a2 2 0 0 1 -2 1.8 H8.2 a2 2 0 0 1 -2 -1.8 z M8.5 8 a3.5 4.5 0 0 1 7 0",
  },
  {
    path: "/family",
    name: "Family",
    icon: "M9 5 a3 3 0 1 0 0.01 0 M3.5 19 a5.5 5.5 0 0 1 11 0 M16.5 8 a2.3 2.3 0 1 0 0.01 0 M16.5 14.5 a4.2 4.2 0 0 1 4 4.5",
  },
];

/** A rail beside the page, or a bar below it on a phone. */
function Rail({ path }: { path: string }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-card lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:items-center lg:border-0 lg:bg-wall lg:py-5 lg:text-white lg:shadow-[inset_-1px_0_rgb(255_255_255/0.14)]">
      <Link href="/" className="hidden rounded-lg outline-white lg:block" aria-label="SousChef, about this app">
        <img src="/thali.svg" alt="" width="40" height="40" />
      </Link>
      <nav aria-label="Screens" className="lg:my-auto">
        <ul className="grid h-16 grid-cols-5 lg:block lg:h-auto lg:space-y-2">
          {PAGES.map((page) => {
            const here = path === page.path || path.startsWith(`${page.path}/`);
            return (
              <li key={page.path} className="relative">
                {here && (
                  <motion.span
                    layoutId="here"
                    className="absolute inset-1 rounded-xl bg-raised lg:inset-0 lg:bg-white/15"
                    transition={{ type: "spring", stiffness: 380, damping: 32 }}
                  />
                )}
                <Link
                  href={page.path}
                  aria-current={here ? "page" : undefined}
                  className={`press relative flex h-full flex-col items-center justify-center gap-1 rounded-xl text-xs font-medium lg:h-16 lg:w-[4.5rem] lg:outline-white ${here ? "text-wall lg:text-white" : "text-ink-3 lg:text-white/80 lg:hover:text-white"}`}
                >
                  <svg
                    width="24"
                    height="24"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d={page.icon} />
                  </svg>
                  {page.name}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="hidden lg:block">
        <PauseMotion short />
      </div>
    </div>
  );
}

export function PauseMotion({ short = false }: { short?: boolean }) {
  const { toggleStill } = useShell();
  const still = useContext(Still);
  const label = still ? "Play motion" : "Pause motion";
  return (
    <button
      type="button"
      onClick={toggleStill}
      aria-label={label}
      title={label}
      className="press inline-flex h-10 min-w-10 items-center justify-center gap-2 rounded-lg px-2 text-sm font-medium outline-white hover:bg-white/15"
    >
      <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
        {still ? <path d="M4 2.5 L13 8 L4 13.5 z" /> : <path d="M3.5 2.5 h3 v11 h-3 z M9.5 2.5 h3 v11 h-3 z" />}
      </svg>
      {!short && label}
    </button>
  );
}

/** The name and the pause button. The rail has both on a wide screen. */
export function PhoneHeader() {
  return (
    <div className="relative flex items-center justify-between gap-4 py-3 lg:hidden">
      <Link href="/" className="title rounded-lg text-xl outline-white">
        SousChef
      </Link>
      <PauseMotion />
    </div>
  );
}
