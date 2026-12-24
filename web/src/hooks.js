import { useCallback, useEffect, useRef, useState } from "react";

// Undo/redo history. Changes within `coalesceMs` of each other merge into one step,
// so typing or dragging a slider is one undo step.
export function useHistory(initial, coalesceMs = 700) {
  const [state, setState] = useState({ past: [], present: initial, future: [] });
  const last = useRef(0);
  const set = useCallback((updater, { coalesce = true } = {}) => {
    setState((s) => {
      const next = typeof updater === "function" ? updater(s.present) : updater;
      if (next === s.present) return s;
      const now = Date.now();
      const merge = coalesce && now - last.current < coalesceMs && s.past.length > 0;
      last.current = now;
      return {
        past: merge ? s.past : [...s.past.slice(-199), s.present],
        present: next,
        future: [],
      };
    });
  }, [coalesceMs]);
  const reset = useCallback((value) => { last.current = 0; setState({ past: [], present: value, future: [] }); }, []);
  const undo = useCallback(() => { last.current = 0; setState((s) => s.past.length ? {
    past: s.past.slice(0, -1), present: s.past[s.past.length - 1], future: [s.present, ...s.future],
  } : s); }, []);
  const redo = useCallback(() => { last.current = 0; setState((s) => s.future.length ? {
    past: [...s.past, s.present], present: s.future[0], future: s.future.slice(1),
  } : s); }, []);
  return { value: state.present, set, reset, undo, redo, canUndo: state.past.length > 0, canRedo: state.future.length > 0 };
}

// Calls fn now and every `ms` while `active`.
export function usePoll(fn, ms, active = true, deps = []) {
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(() => {
    if (!active) return undefined;
    saved.current();
    const id = setInterval(() => saved.current(), ms);
    return () => clearInterval(id);
  }, [ms, active, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
}

export function useLocalStorage(key, initial) {
  const [v, setV] = useState(() => {
    try {
      const s = localStorage.getItem(key);
      return s === null ? initial : JSON.parse(s);
    } catch { return initial; }
  });
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* full */ } }, [key, v]);
  return [v, setV];
}
