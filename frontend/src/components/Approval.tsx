import { motion } from "motion/react";
import { useState } from "react";

import { approve, type Proposal, undo } from "../lib/api";

type Props = {
  chat: string;
  batch: string;
  proposals: Proposal[];
  active: boolean;
  dish: string | null;
  onSaved: () => void;
};

type Status = "asking" | "busy" | "saved" | "declined" | "undone" | "failed";

/** Nothing is saved until the person presses the button, and then only what is ticked. */
export function Approval({ chat, batch, proposals, active, dish, onSaved }: Props) {
  const [ticked, setTicked] = useState(() => new Set(proposals.map((p) => p.number)));
  const [status, setStatus] = useState<Status>("asking");
  const [message, setMessage] = useState("");
  const [saved, setSaved] = useState<number[]>([]);

  async function run(work: () => Promise<[Status, string]>, onError: Status) {
    setStatus("busy");
    try {
      const [next, text] = await work();
      setStatus(next);
      setMessage(text);
      onSaved();
    } catch (error) {
      setStatus(onError);
      setMessage(error instanceof Error ? error.message : "That did not work. Please try again.");
    }
  }

  const save = () =>
    run(async () => {
      const numbers = [...ticked].sort((a, b) => a - b);
      const done = await approve(chat, batch, numbers);
      if (done.saved) setSaved(numbers);
      return [done.saved ? "saved" : "failed", done.saved ? "" : done.message];
    }, "asking");

  const decline = () =>
    run(async () => {
      await approve(chat, batch, []);
      return ["declined", ""];
    }, "asking");

  const takeBack = () =>
    run(async () => {
      await undo(batch);
      return ["undone", ""];
    }, "saved");

  const count = ticked.size;
  const open = active && (status === "asking" || status === "busy");
  const heading =
    status === "saved"
      ? "Saved"
      : status === "undone"
        ? "Undone, everything is as it was"
        : status === "declined"
          ? "Not saved"
          : status === "failed"
            ? "Not saved"
            : active
              ? "Save these changes?"
              : "Not saved, because you asked something else";

  const list = status === "saved" ? proposals.filter((p) => saved.includes(p.number)) : proposals;
  return (
    <motion.section
      className="rounded-2xl border border-line bg-card p-5"
      aria-label="Changes to approve"
      initial={{ opacity: 0, y: 36 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 210, damping: 24, delay: 0.55 }}
    >
      <h3 className="font-semibold" aria-live="polite">
        {heading}
      </h3>
      {open && dish && <p className="mt-1 text-sm text-ink-2">What to buy is for {dish}</p>}
      {(open || status === "saved") && (
        <ul className="mt-3">
          {list.map((p, i) => (
            <li key={p.number} className="border-t border-line first:border-t-0">
              {open ? (
                <label className="flex cursor-pointer gap-3 py-2 text-sm">
                  <input
                    type="checkbox"
                    className="mt-0.5 size-[1.125rem] shrink-0 accent-wall"
                    checked={ticked.has(p.number)}
                    disabled={status === "busy"}
                    onChange={() => {
                      const next = new Set(ticked);
                      if (!next.delete(p.number)) next.add(p.number);
                      setTicked(next);
                    }}
                  />
                  {p.text}
                </label>
              ) : (
                <p className="flex items-center gap-3 py-2 text-sm text-ink-2">
                  <svg
                    width="18"
                    height="18"
                    viewBox="0 0 18 18"
                    fill="none"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="shrink-0"
                    aria-hidden="true"
                  >
                    <motion.circle
                      cx="9"
                      cy="9"
                      r="9"
                      className="fill-leaf"
                      initial={{ scale: 0 }}
                      animate={{ scale: 1 }}
                      transition={{ type: "spring", stiffness: 420, damping: 20, delay: i * 0.12 }}
                    />
                    <motion.path
                      d="M5 9.4 L8 12.2 L13 6.4"
                      stroke="white"
                      strokeWidth="2"
                      initial={{ pathLength: 0 }}
                      animate={{ pathLength: 1 }}
                      transition={{ duration: 0.3, delay: 0.15 + i * 0.12 }}
                    />
                  </svg>
                  {p.text}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {message && (
        <p className="mt-3 text-sm text-chilli" role="alert">
          {message}
        </p>
      )}
      {open && (
        <div className="mt-4 flex gap-2">
          <button
            type="button"
            onClick={save}
            disabled={!count || status === "busy"}
            className="press h-11 rounded-lg bg-turmeric px-5 font-semibold hover:bg-turmeric-deep disabled:opacity-50"
          >
            {status === "busy" ? "Saving…" : count === 1 ? "Save 1 change" : `Save ${count} changes`}
          </button>
          <button
            type="button"
            onClick={decline}
            disabled={status === "busy"}
            className="press h-11 rounded-lg px-4 font-medium hover:bg-raised"
          >
            Not now
          </button>
        </div>
      )}
      {status === "saved" && (
        <button
          type="button"
          onClick={takeBack}
          className="press mt-3 h-10 rounded-lg border border-line bg-raised px-4 text-sm font-medium hover:bg-ground"
        >
          Undo
        </button>
      )}
    </motion.section>
  );
}
