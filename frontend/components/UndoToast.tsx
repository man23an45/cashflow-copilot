"use client";

// Undo for actions that discard something (new conversation, reset records,
// removing statements). The action happens at once; Undo restores it for 10 s.
import { t } from "@/lib/strings/en";
import { Check } from "lucide-react";
import { useEffect, useState } from "react";

export type Undo = { message: string; undo: () => void };

export function UndoToast({ item, onClose, label = t.common.undo }: { item: Undo | null; onClose: () => void; label?: string }) {
  // ten seconds, but never taken away from under a keyboard or a pointer that is on it
  const [held, setHeld] = useState(false);
  useEffect(() => { setHeld(false); }, [item]);
  useEffect(() => {
    if (!item || held) return;
    const id = setTimeout(onClose, 10000);
    return () => clearTimeout(id);
  }, [item, held, onClose]);

  if (!item) return null;
  return (
    <div className="toast" role="status" onFocus={(e) => setHeld(e.target.matches(":focus-visible"))} onBlur={() => setHeld(false)}
         onPointerEnter={(e) => setHeld(e.pointerType === "mouse")} onPointerLeave={() => setHeld(false)}>
      <span>{item.message}</span>
      <button type="button" className="btn btn-sm" onClick={(e) => {
        const byKey = e.currentTarget.matches(":focus-visible");
        item.undo(); onClose();
        if (byKey) requestAnimationFrame(() => document.querySelector<HTMLElement>("#question, #today-question")?.focus());   // the button is gone
      }}>{label}</button>
    </div>
  );
}

/** The same quiet line for something that worked ("nov.csv: 42 transactions added."), gone after a few seconds. */
export function DoneToast({ text, onClose }: { text: string | null; onClose: () => void }) {
  useEffect(() => {
    if (!text) return;
    const id = setTimeout(onClose, 6000);
    return () => clearTimeout(id);
  }, [text, onClose]);
  return text ? <div className="toast toast-done" aria-hidden="true"><Check /><span>{text}</span></div> : null;   // announced by the shell
}
