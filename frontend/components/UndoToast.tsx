"use client";

// Undo for actions that discard something (new conversation, reset records,
// removing statements). The action happens at once; Undo restores it for 10 s.
import { t } from "@/lib/strings/en";
import { useEffect } from "react";

export type Undo = { message: string; undo: () => void };

export function UndoToast({ item, onClose }: { item: Undo | null; onClose: () => void }) {
  useEffect(() => {
    if (!item) return;
    const t = setTimeout(onClose, 10000);
    return () => clearTimeout(t);
  }, [item, onClose]);

  if (!item) return null;
  return (
    <div className="toast" role="status">
      <span>{item.message}</span>
      <button type="button" className="btn btn-sm" onClick={() => { item.undo(); onClose(); }}>{t.common.undo}</button>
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
  return text ? <div className="toast toast-done" aria-hidden="true"><span>✓ {text}</span></div> : null;   // announced by the shell
}
