import { useState } from "react";

type Props = { working: boolean; onAsk: (request: string) => void; onStop: () => void };

export function Composer({ working, onAsk, onStop }: Props) {
  const [text, setText] = useState("");
  const ready = text.trim().length > 0 && !working;

  function send() {
    if (!ready) return;
    onAsk(text.trim());
    setText("");
  }

  return (
    <form
      className="flex items-end gap-2 rounded-xl border border-line bg-card p-2 shadow-[0_8px_24px_rgb(27_35_32/0.08)] focus-within:border-ink"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <textarea
        aria-label="Your request"
        placeholder="Dinner for tonight, under ₹200"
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
        className="field-sizing-content max-h-40 min-h-11 flex-1 resize-none bg-transparent px-3 py-2 outline-none placeholder:text-ink-3"
      />
      {working ? (
        <button type="button" onClick={onStop} className="press h-11 rounded-lg border border-line bg-raised px-5 font-semibold hover:bg-ground">
          Stop
        </button>
      ) : (
        <button type="submit" disabled={!ready} className="press h-11 rounded-lg bg-turmeric px-5 font-semibold hover:bg-turmeric-deep disabled:bg-raised disabled:text-ink-3">
          Ask
        </button>
      )}
    </form>
  );
}
