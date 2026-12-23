import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { useStill, useTick } from "../lib/still";

type Props = {
  working: boolean;
  /** Shown one after another in the empty box. */
  hints: string[];
  onAsk: (request: string) => void;
  onStop: () => void;
};

export function Composer({ working, hints, onAsk, onStop }: Props) {
  const [text, setText] = useState("");
  const hint = hints[useTick(3800, !useStill() && !text) % hints.length];
  const ready = text.trim().length > 0 && !working;

  function send() {
    if (!ready) return;
    onAsk(text.trim());
    setText("");
  }

  return (
    <form
      className="flex items-end gap-2 rounded-2xl border border-line bg-card p-2 shadow-[0_8px_24px_rgb(27_35_32/0.1)] transition-colors focus-within:border-wall"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <div className="relative flex flex-1">
        {!text && (
          <span
            className="pointer-events-none absolute inset-x-3 top-2 h-7 overflow-hidden text-ink-3"
            aria-hidden="true"
          >
            <AnimatePresence initial={false}>
              <motion.span
                key={hint}
                className="absolute inset-x-0 truncate"
                initial={{ y: 26, opacity: 0 }}
                animate={{ y: 0, opacity: 1 }}
                exit={{ y: -26, opacity: 0 }}
              >
                {hint}
              </motion.span>
            </AnimatePresence>
          </span>
        )}
        <textarea
          aria-label="Your request"
          rows={1}
          maxLength={2000}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // Not while a Hindi or other keyboard is still putting a word together.
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              send();
            }
          }}
          className="field-sizing-content max-h-40 min-h-11 flex-1 resize-none bg-transparent px-3 py-2 outline-none"
        />
      </div>
      {working ? (
        <button
          type="button"
          onClick={onStop}
          className="press h-11 rounded-lg border border-line bg-raised px-5 font-semibold hover:bg-ground"
        >
          Stop
        </button>
      ) : (
        <button
          type="submit"
          disabled={!ready}
          className="press h-11 rounded-lg bg-turmeric px-5 font-semibold hover:bg-turmeric-deep disabled:bg-raised disabled:text-ink-3"
        >
          Ask
        </button>
      )}
    </form>
  );
}
