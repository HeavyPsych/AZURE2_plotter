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

// [whether `text` was copied: true, false when the browser does not allow it, null before; copy()]
export function useCopy(text) {
  const [copied, setCopied] = useState(null);
  useEffect(() => setCopied(null), [text]);
  const copy = async () => { try { await navigator.clipboard.writeText(text); setCopied(true); } catch { setCopied(false); } };
  return [copied, copy];
}

// Whether this media query is true now.
export function useMedia(query) {
  const [on, setOn] = useState(() => matchMedia(query).matches);
  useEffect(() => {
    const m = matchMedia(query), f = () => setOn(m.matches);
    f();
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, [query]);
  return on;
}

// Whether the window has the focus. What moves by itself stops without it: a fit on the same computer needs the processor.
export function useInUse() {
  const [used, setUsed] = useState(() => document.hasFocus());
  useEffect(() => {
    const on = () => setUsed(true), off = () => setUsed(false);
    window.addEventListener("focus", on); window.addEventListener("blur", off);
    return () => { window.removeEventListener("focus", on); window.removeEventListener("blur", off); };
  }, []);
  return used;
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

// What is being worked on belongs to one tab of the browser: two tabs would write over each other's figure. A tab keeps its own
// (sessionStorage, which a reload does not empty); a new tab starts with what was changed last in any of them (localStorage).
export const tabStorage = {
  get(key) {
    try { const s = sessionStorage.getItem(key) ?? localStorage.getItem(key); return s === null ? null : JSON.parse(s); } catch { return null; }
  },
  set(key, value) {
    const s = JSON.stringify(value);
    for (const store of [sessionStorage, localStorage]) try { store.setItem(key, s); } catch { /* full */ }
  },
  remove(key) { for (const store of [sessionStorage, localStorage]) try { store.removeItem(key); } catch { /* not allowed */ } },
};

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

export function useTabStorage(key, initial) {
  const [v, setV] = useState(() => tabStorage.get(key) ?? initial);
  useEffect(() => { tabStorage.set(key, v); }, [key, v]);
  return [v, setV];
}
