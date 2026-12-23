import { useCallback, useEffect, useRef, useState } from "react";

const MOST = 200;

export interface History<T> {
  now: T;
  /** Changes with the same `merge` that follow each other are undone together. */
  set: (change: T | ((old: T) => T), merge?: string) => void;
  undo: () => void;
  redo: () => void;
  canUndo: boolean;
  canRedo: boolean;
}

/** State that can be undone. The states must never be changed in place. */
export function useHistory<T>(first: T, onChange: (now: T) => void): History<T> {
  const [state, setState] = useState({ past: [] as T[], now: first, future: [] as T[], merge: "" });
  const current = useRef(state);
  const tell = useRef(onChange);
  tell.current = onChange;

  const go = useCallback((next: typeof state) => {
    if (next === current.current) return;
    const changed = next.now !== current.current.now;
    current.current = next;
    setState(next);
    if (changed) tell.current(next.now);
  }, []);
  const set = useCallback(
    (change: T | ((old: T) => T), merge = "") => {
      const { past, now, merge: before } = current.current;
      const next = typeof change === "function" ? (change as (old: T) => T)(now) : change;
      if (next === now) return;
      const joined = merge && merge === before;
      go({ past: joined ? past : [...past, now].slice(-MOST), now: next, future: [], merge });
    },
    [go],
  );
  const undo = useCallback(() => {
    const { past, now, future } = current.current;
    if (past.length) go({ past: past.slice(0, -1), now: past.at(-1)!, future: [now, ...future], merge: "" });
  }, [go]);
  const redo = useCallback(() => {
    const { past, now, future } = current.current;
    if (future.length) go({ past: [...past, now], now: future[0]!, future: future.slice(1), merge: "" });
  }, [go]);
  return { now: state.now, set, undo, redo, canUndo: state.past.length > 0, canRedo: state.future.length > 0 };
}

export const isTyping = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

/** Ctrl+Z and Ctrl+Y, except while somebody writes in a field that has its own. */
export function useUndoKeys({ undo, redo }: Pick<History<unknown>, "undo" | "redo">, enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const press = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || isTyping(event.target)) return;
      const key = event.key.toLowerCase();
      if (key !== "z" && key !== "y") return;
      event.preventDefault();
      if (key === "y" || event.shiftKey) redo();
      else undo();
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, [undo, redo, enabled]);
}
